#!/usr/bin/env python3
"""
Tailored Training for SRS/SDS Section Classifier
===============================================

Pipeline:
- Use ImprovedSectionParser to extract sections and raw text
- Build robust, label-stable dataset with stratification and min-length filtering
- Train DistilBERT + LoRA with class-weighted loss and dynamic TrainingArguments
- Save model, tokenizer, label mapping, and evaluation artifacts
"""

from __future__ import annotations

import os
import sys
import json
try:
    import torch
except Exception:
    torch = None  # Allow build-only mode without torch installed
import logging
import warnings
from pathlib import Path
import re
from typing import Dict, List, Tuple, Any
import argparse
import inspect
import numpy as np
import pandas as pd
from datetime import datetime
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
# Lazy/guarded heavy imports so build-only can run without full ML stack
try:
    from transformers import (
        DistilBertTokenizer, DistilBertForSequenceClassification,
        TrainingArguments, Trainer, DataCollatorWithPadding
    )
except Exception:
    DistilBertTokenizer = None  # type: ignore
    DistilBertForSequenceClassification = None  # type: ignore
    TrainingArguments = object  # type: ignore
    class Trainer:  # type: ignore
        def __init__(self, *args, **kwargs):
            raise ImportError("Transformers not available. Install dependencies to train.")
    class DataCollatorWithPadding:  # type: ignore
        def __init__(self, *args, **kwargs):
            pass
try:
    from peft import LoraConfig, get_peft_model, TaskType
except Exception:
    LoraConfig = None  # type: ignore
    get_peft_model = None  # type: ignore
    TaskType = None  # type: ignore
try:
    from datasets import Dataset
except Exception:
    Dataset = None  # type: ignore

warnings.filterwarnings("ignore")
os.environ['TOKENIZERS_PARALLELISM'] = 'false'
os.environ.setdefault('TRANSFORMERS_OFFLINE', '1')
os.environ.setdefault('HF_DATASETS_OFFLINE', '1')

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DatasetBuilder:
    def __init__(self, min_words: int = 30):
        from src.document_processor import DocumentProcessor
        self.dp = DocumentProcessor()
        self.min_words = min_words
        # Canonical label map to reduce class fragmentation
        self.canonical_map = {
            # Introductory
            'introduction': 'introduction', 'overview': 'introduction', 'purpose': 'introduction',
            'scope': 'scope',
            # Product/Overall
            'overall_description': 'introduction', 'product_perspective': 'introduction', 'product_functions': 'functional_requirements',
            'definitions': 'appendix', 'glossary': 'appendix', 'appendices': 'appendix', 'appendix': 'appendix', 'references': 'appendix',
            # Interfaces collapsed
            'external_interface': 'interfaces', 'user_interface': 'interfaces', 'hardware_interface': 'interfaces', 'software_interface': 'interfaces', 'communication_interface': 'interfaces',
            # Requirements
            'functional_requirements': 'functional_requirements',
            'non_functional_requirements': 'non_functional_requirements', 'performance': 'non_functional_requirements', 'security': 'non_functional_requirements',
            # Environment/Constraints
            'operating_environment': 'constraints_assumptions', 'constraints': 'constraints_assumptions', 'assumptions': 'constraints_assumptions',
            # Design/Architecture (SDS)
            'system_architecture': 'architecture_design', 'architectural_description': 'architecture_design', 'design_overview': 'architecture_design',
            'detailed_components': 'component_design', 'component_description': 'component_design',
            'user_interface_design': 'ui_design', 'ui_design': 'ui_design',
            'data_model': 'data_and_api', 'api_design': 'data_and_api',
            'pseudocode': 'implementation_detail',
            # Testing/Deployment
            'testing': 'testing', 'verification': 'testing', 'validation': 'testing', 'deployment': 'deployment',
        }

        # Doc-type mapping of canonical labels
        self.srs_major = {
            'introduction', 'scope', 'functional_requirements', 'interfaces', 'constraints_assumptions',
        }
        self.sds_major = {
            'architecture_design', 'component_design', 'ui_design', 'data_and_api', 'implementation_detail', 'deployment', 'design_decisions'
        }

    def _detect_doc_type(self, filename: str, text: str, labels: List[str]) -> str:
        """Heuristic doc-type detection: SRS, SDS, or COMBINED."""
        name = (filename or '').lower()
        t = (text or '').lower()
        # filename hints
        name_bias = 0
        if 'srs' in name:
            name_bias = 2
        elif 'sds' in name or 'design' in name:
            name_bias = -2
        # token counts
        def score(tokens: List[str]) -> int:
            s = 0
            for patt in tokens:
                s += len(re.findall(patt, t, flags=re.IGNORECASE))
            return s
        srs_tokens = [r"requirement", r"functional requirement", r"non[- ]?functional", r"\bshall\b", r"use case", r"user story"]
        sds_tokens = [r"architecture", r"system design", r"component", r"pseudocode", r"api", r"deployment", r"class diagram", r"sequence diagram", r"data model"]
        srs_score = score(srs_tokens)
        sds_score = score(sds_tokens)
        # label-based evidence
        srs_cues = sum(1 for lab in labels if lab in self.srs_major)
        sds_cues = sum(1 for lab in labels if lab in self.sds_major)
        final_srs = srs_score*2 + srs_cues + max(0, name_bias)
        final_sds = sds_score*2 + sds_cues + max(0, -name_bias)
        if final_srs >= 6 and final_sds >= 6:
            return 'COMBINED'
        if final_srs >= final_sds:
            return 'SRS'
        return 'SDS'

    def _label_doc_type(self, canonical_label: str, fallback: str) -> str:
        if canonical_label in self.srs_major:
            return 'SRS'
        if canonical_label in self.sds_major:
            return 'SDS'
        return fallback or 'Unknown'

    def iter_files(self, roots: List[Path]) -> List[Path]:
        """Recursively collect files from roots, de-duplicated by real path."""
        files: List[Path] = []
        seen: set[Path] = set()
        for r in roots:
            if not r.exists():
                continue
            for ext in ("*.pdf", "*.docx", "*.doc"):
                for f in r.rglob(ext):
                    try:
                        rp = f.resolve()
                    except Exception:
                        rp = f
                    if rp in seen:
                        continue
                    if f.name.startswith("._"):
                        continue
                    files.append(f)
                    seen.add(rp)
        return files

    def build(self) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
        """Build dataset from default raw folders, including top-level files under data/raw."""
        roots = [Path("data/raw"), Path("data/raw/SRS"), Path("data/raw/SDS")]
        files = self.iter_files(roots)
        logger.info(f"Found {len(files)} docs")
        rows: List[Dict[str, Any]] = []
        for f in files:
            try:
                out = self.dp.parse_document_with_text(str(f), keep_preamble=True)
                secs = out.get('sections', [])
                full_text = out.get('text', '')
                # First pass: get canonical labels for doc-type inference
                prelim_labels: List[str] = []
                prelim_texts: List[Tuple[str, str, str]] = []  # (title, content, canon_label)
                for s in secs:
                    title = (s.get('title') or '').strip()
                    content = (s.get('content') or '').strip()
                    text = (title + "\n\n" + content).strip()
                    if len(text.split()) < self.min_words:
                        continue
                    t_low = title.lower()
                    norm = re.sub(r"\s+", "_", t_low)
                    raw_label = norm if re.fullmatch(r"[a-z_]{3,}", norm) else self._label_from_title(t_low)
                    label = self._canonicalize_label(raw_label, text)
                    prelim_labels.append(label)
                    prelim_texts.append((title, content, label))

                doc_type_auto = self._detect_doc_type(f.name, full_text, prelim_labels)
                # Second pass: emit rows with per-section doc_type and doc suffix for combined docs
                for title, content, label in prelim_texts:
                    text = (title + "\n\n" + content).strip()
                    sec_doc_type = self._label_doc_type(label, doc_type_auto)
                    # Prefix text with a doc-type token to condition the model slightly
                    tag = f"[{sec_doc_type}] " if sec_doc_type in ('SRS','SDS') else ''
                    doc_id = f.name if sec_doc_type not in ('SRS','SDS') else f"{f.name}__{sec_doc_type}"
                    rows.append({
                        'text': tag + text,
                        'label': label,
                        'doc': doc_id,
                        'doc_type': sec_doc_type,
                        'section_title': title
                    })
            except Exception as e:
                logger.error(f"Failed {f}: {e}")
        if not rows:
            logger.error("No training rows constructed")
            sys.exit(1)
        # Merge ultra-rare labels into 'other' for stability
        # Collapse ultra-rare labels only when dataset is sufficiently large
        counts = {}
        for r in rows:
            counts[r['label']] = counts.get(r['label'], 0) + 1
        if len(rows) >= 200:
            rare = {k for k,v in counts.items() if v < 5}
            if rare:
                for r in rows:
                    if r['label'] in rare:
                        r['label'] = 'other'
        # Stable label ordering
        labels_sorted = sorted(list({r['label'] for r in rows}))
        label_mapping = {lab: i for i, lab in enumerate(labels_sorted)}
        for r in rows:
            r['label_id'] = label_mapping[r['label']]
        logger.info(f"Dataset: {len(rows)} examples, {len(label_mapping)} classes")
        return rows, label_mapping

    def build_from_paths(self, file_paths: List[str]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
        """Build dataset exclusively from provided file paths."""
        files = []
        seen: set[Path] = set()
        for p in file_paths:
            f = Path(p)
            if not f.exists():
                logger.warning(f"Skip missing file: {p}")
                continue
            try:
                rp = f.resolve()
            except Exception:
                rp = f
            if rp in seen:
                continue
            files.append(f)
            seen.add(rp)

        logger.info(f"Building from provided files: {len(files)}")
        rows: List[Dict[str, Any]] = []
        for f in files:
            try:
                out = self.dp.parse_document_with_text(str(f), keep_preamble=True)
                secs = out.get('sections', [])
                full_text = out.get('text', '')
                prelim_labels: List[str] = []
                prelim_texts: List[Tuple[str, str, str]] = []
                for s in secs:
                    title = (s.get('title') or '').strip()
                    content = (s.get('content') or '').strip()
                    text = (title + "\n\n" + content).strip()
                    if len(text.split()) < self.min_words:
                        continue
                    title_low = title.lower()
                    norm = re.sub(r"\s+", "_", title_low)
                    raw_label = norm if re.fullmatch(r"[a-z_]{3,}", norm) else self._label_from_title(title_low)
                    label = self._canonicalize_label(raw_label, text)
                    prelim_labels.append(label)
                    prelim_texts.append((title, content, label))
                doc_type_auto = self._detect_doc_type(f.name, full_text, prelim_labels)
                for title, content, label in prelim_texts:
                    text = (title + "\n\n" + content).strip()
                    sec_doc_type = self._label_doc_type(label, doc_type_auto)
                    tag = f"[{sec_doc_type}] " if sec_doc_type in ('SRS','SDS') else ''
                    doc_id = f.name if sec_doc_type not in ('SRS','SDS') else f"{f.name}__{sec_doc_type}"
                    rows.append({
                        'text': tag + text,
                        'label': label,
                        'doc': doc_id,
                        'doc_type': sec_doc_type,
                        'section_title': title
                    })
            except Exception as e:
                logger.error(f"Failed {f}: {e}")

        if not rows:
            logger.error("No training rows constructed from provided files")
            sys.exit(1)

        # For explicit files (often small), avoid collapsing to 'other' too aggressively
        counts = {}
        for r in rows:
            counts[r['label']] = counts.get(r['label'], 0) + 1
        if len(rows) >= 200:
            rare = {k for k,v in counts.items() if v < 5}
            if rare:
                for r in rows:
                    if r['label'] in rare:
                        r['label'] = 'other'
        labels_sorted = sorted(list({r['label'] for r in rows}))
        label_mapping = {lab: i for i, lab in enumerate(labels_sorted)}
        for r in rows:
            r['label_id'] = label_mapping[r['label']]
        logger.info(f"Dataset: {len(rows)} examples, {len(label_mapping)} classes (from explicit files)")
        return rows, label_mapping

    def _label_from_title(self, title: str) -> str:
        t = title.lower().strip()
        # match longer keys first
        keys = [
            ('non_functional_requirements', ['non functional','non-functional','quality requirements','performance','security','availability','reliability']),
            ('functional_requirements', ['functional requirements','system features','features','requirements']),
            ('system_architecture', ['architecture','architectural description','system design','design overview']),
            ('user_interface', ['user interface','ui','ux','interface design']),
            ('testing', ['testing','test cases','verification','validation']),
            ('introduction', ['introduction','overview','purpose']),
            ('scope', ['scope','product scope']),
            ('definitions', ['glossary','definitions','terminology']),
            ('appendices', ['appendix','appendices','references']),
            ('interfaces', ['interfaces','user interfaces','external interface','hardware interface','software interface','communication interface']),
            ('system_architecture', ['architecture','architectural','design overview']),
            ('detailed_components', ['component','modules','subsystems','detailed design']),
            ('user_interface_design', ['ui design','ux design','wireframe','screens']),
            ('data_model', ['data model','er diagram','database schema']),
            ('api_design', ['api','endpoint','swagger','openapi']),
        ]
        for lab, pats in keys:
            for p in pats:
                if p in t:
                    return lab
        return 'other'

    def _canonicalize_label(self, raw: str, text: str) -> str:
        r = raw.strip().lower()
        # direct map
        if r in self.canonical_map:
            return self.canonical_map[r]
        # normalize simple plurals/underscores
        r = re.sub(r"\s+", "_", r)
        r = r.strip('_')
        if r in self.canonical_map:
            return self.canonical_map[r]
        # content hints for NFR vs FR
        low = (text or '').lower()
        if any(k in low for k in ['shall', 'must', 'should']):
            if any(k in low for k in ['latency','uptime','throughput','secure','encrypt','performance','response time']):
                return 'non_functional_requirements'
            return 'functional_requirements'
        return r if re.fullmatch(r"[a-z_]{3,}", r) else 'other'


class WeightedTrainer(Trainer):
    def __init__(self, class_weights: Any | None = None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.class_weights = class_weights

    def compute_loss(self, model, inputs, return_outputs: bool = False, num_items_in_batch: int | None = None, **kwargs):
        labels = inputs.get('labels')
        outputs = model(**inputs)
        logits = outputs.get('logits')
        loss_fct = torch.nn.CrossEntropyLoss(weight=self.class_weights.to(logits.device) if self.class_weights is not None else None)
        loss = loss_fct(logits, labels)
        return (loss, outputs) if return_outputs else loss


class TrainerRunner:
    def __init__(self, output_dir: str = 'models/section_classifier', results_dir: str = 'training_results'):
        self.output_dir = Path(output_dir)
        self.results_dir = Path(results_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        # Ensure online access to download models if not cached
        os.environ['TRANSFORMERS_OFFLINE'] = '0'
        os.environ['HF_DATASETS_OFFLINE'] = '0'
        # Load tokenizer (download if needed)
        self.tokenizer = DistilBertTokenizer.from_pretrained('distilbert-base-uncased', local_files_only=False)
        # Set device only if torch is available; otherwise defer to training-time error
        self.device = (torch.device('cuda' if (torch and torch.cuda.is_available()) else 'cpu') if torch else 'cpu')

    def create_model(self, num_labels: int):
        base = DistilBertForSequenceClassification.from_pretrained('distilbert-base-uncased', num_labels=num_labels, local_files_only=False)
        lcfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.1, target_modules=['q_lin','k_lin','v_lin','out_lin'], task_type=TaskType.SEQ_CLS)
        model = get_peft_model(base, lcfg)
        return model

    def make_args(self, num_epochs: int = 4):
        ta_sig = inspect.signature(TrainingArguments.__init__)
        allowed = set(ta_sig.parameters.keys())
        kw = {
            'output_dir': str(self.output_dir),
            'num_train_epochs': num_epochs,
            'per_device_train_batch_size': 8,
            'per_device_eval_batch_size': 8,
            'learning_rate': 2e-4,
            'warmup_steps': 100,
            'weight_decay': 0.01,
            'logging_dir': str(self.results_dir / 'logs'),
            'logging_steps': 50,
        }
        # No eval/save during train for max compatibility
        if 'evaluation_strategy' in allowed:
            kw['evaluation_strategy'] = 'no'
        if 'save_strategy' in allowed:
            kw['save_strategy'] = 'no'
        if 'report_to' in allowed:
            kw['report_to'] = None
        return TrainingArguments(**{k: v for k, v in kw.items() if k in allowed})

    def run(self, rows: List[Dict[str, Any]], label_mapping: Dict[str, int], num_epochs: int = 4, focus_file: str | None = None, focus_multiplier: int = 3):
        if torch is None:
            raise ImportError("PyTorch is required for training. Install torch to proceed or run with --build-only.")
        df = pd.DataFrame(rows)
        # Document-level split to avoid leakage (ensure sections of one doc stay together)
        rng = np.random.RandomState(42)
        docs = sorted(df['doc'].unique().tolist())
        rng.shuffle(docs)
        test_size = 0.2 if len(docs) > 4 else 0.25
        cut = max(1, int(len(docs) * test_size))
        val_docs = set(docs[:cut])
        train_docs = set(docs[cut:]) if len(docs) - cut >= 1 else set(docs)
        train_df = df[df['doc'].isin(train_docs)].reset_index(drop=True)
        val_df = df[df['doc'].isin(val_docs)].reset_index(drop=True)
        # Optional oversampling of a focus file to bias learning while still using all data
        if focus_file:
            try:
                ff = Path(focus_file).name
                focus_rows = train_df[train_df['doc'] == ff]
                if not focus_rows.empty and focus_multiplier > 1:
                    # Concatenate extra copies (keep val_df untouched)
                    train_df = pd.concat([train_df] + [focus_rows.copy() for _ in range(focus_multiplier - 1)], ignore_index=True)
                    logger.info(f"Oversampled focus file '{ff}' x{focus_multiplier} in training set (train size={len(train_df)})")
            except Exception as e:
                logger.warning(f"Focus oversampling skipped: {e}")

        train_ds = Dataset.from_pandas(train_df[['text','label_id']]).rename_column('label_id','labels').map(lambda e: self.tokenizer(e['text'], truncation=True, padding=True, max_length=512), batched=True)
        val_ds = Dataset.from_pandas(val_df[['text','label_id']]).rename_column('label_id','labels').map(lambda e: self.tokenizer(e['text'], truncation=True, padding=True, max_length=512), batched=True)

        # Class weights to mitigate imbalance
        counts = df['label_id'].value_counts().sort_index()
        weights = (counts.max() / counts).astype('float32').values
        class_weights = torch.tensor(weights)

        model = self.create_model(num_labels=len(label_mapping))
        args = self.make_args(num_epochs)
        collator = DataCollatorWithPadding(tokenizer=self.tokenizer)
        trainer = WeightedTrainer(class_weights=class_weights, model=model, args=args, train_dataset=train_ds, eval_dataset=val_ds, tokenizer=self.tokenizer, data_collator=collator)
        trainer.train()
        trainer.save_model()
        self.tokenizer.save_pretrained(str(self.output_dir))
        # Save label mappings both ways for robust inference
        with open(self.output_dir / 'label_to_id.json', 'w', encoding='utf-8') as f:
            json.dump(label_mapping, f, indent=2)
        id_to_label = {str(v): k for k, v in sorted(label_mapping.items(), key=lambda kv: kv[1])}
        with open(self.output_dir / 'id_to_label.json', 'w', encoding='utf-8') as f:
            json.dump(id_to_label, f, indent=2)
        with open(self.output_dir / 'training_config.json', 'w', encoding='utf-8') as f:
            json.dump({'args': vars(args)}, f, indent=2, default=str)

        # Evaluate
        preds = trainer.predict(val_ds)
        y_pred = np.argmax(preds.predictions, axis=1)
        y_true = preds.label_ids
        acc = accuracy_score(y_true, y_pred)
        # Ensure metrics cover all labels in a stable order even if some are absent in y_true/y_pred
        labels_idx = list(range(len(label_mapping)))
        target_names = [k for k,_ in sorted(label_mapping.items(), key=lambda kv: kv[1])]
        report = classification_report(y_true, y_pred, labels=labels_idx, target_names=target_names, output_dict=True, zero_division=0)
        cm = confusion_matrix(y_true, y_pred, labels=labels_idx).tolist()
        with open(self.results_dir / 'evaluation_results.json', 'w', encoding='utf-8') as f:
            json.dump({'accuracy': acc, 'report': report, 'cm': cm, 'labels': label_mapping, 'ts': datetime.now().isoformat()}, f, indent=2)
        logger.info(f"Accuracy: {acc:.4f}")


def _persist_dataset(rows: List[Dict[str, Any]], label_map: Dict[str, int]):
    """Persist constructed dataset and simple stats for reproducibility."""
    out_dir = Path("data/training")
    out_dir.mkdir(parents=True, exist_ok=True)
    # Save flat rows
    with open(out_dir / 'training_data.json', 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=2)
    # Save label mapping
    with open(out_dir / 'label_mapping.json', 'w', encoding='utf-8') as f:
        json.dump(label_map, f, indent=2)
    # Simple stats
    by_label: Dict[str, int] = {}
    by_doc: Dict[str, int] = {}
    for r in rows:
        by_label[r['label']] = by_label.get(r['label'], 0) + 1
        by_doc[r['doc']] = by_doc.get(r['doc'], 0) + 1
    stats = {
        'total_examples': len(rows),
        'num_labels': len(label_map),
        'by_label': by_label,
        'by_doc': by_doc,
        'ts': datetime.now().isoformat()
    }
    with open(out_dir / 'dataset_statistics.json', 'w', encoding='utf-8') as f:
        json.dump(stats, f, indent=2)
    # Section coverage by document (list of titles captured)
    coverage: Dict[str, List[str]] = {}
    for r in rows:
        doc = r.get('doc') or 'unknown'
        title = r.get('section_title') or ''
        coverage.setdefault(doc, [])
        if title and title not in coverage[doc]:
            coverage[doc].append(title)
    with open(out_dir / 'section_coverage.json', 'w', encoding='utf-8') as f:
        json.dump(coverage, f, indent=2)


def main():
    parser = argparse.ArgumentParser(description="Train SRS/SDS section classifier")
    parser.add_argument('--single-file', type=str, default=None, help='Train using only this file (e.g., data/raw/FYP_Merged_Doc_Final (2).pdf)')
    parser.add_argument('--min-words', type=int, default=30, help='Minimum words per training example')
    parser.add_argument('--build-only', action='store_true', help='Only build and persist dataset, skip training')
    parser.add_argument('--num-epochs', type=int, default=4, help='Training epochs (use 1 for quick test)')
    parser.add_argument('--focus-file', type=str, default=None, help='Path to a focus document to oversample during training (not used in validation)')
    parser.add_argument('--focus-multiplier', type=int, default=3, help='How many times to oversample the focus document in training')
    args = parser.parse_args()

    builder = DatasetBuilder(min_words=args.min_words)
    if args.single_file:
        logger.info(f"Building dataset from single file: {args.single_file}")
        rows, label_map = builder.build_from_paths([args.single_file])
    else:
        logger.info("Building dataset from raw SRS/SDS…")
        rows, label_map = builder.build()

    # Persist dataset for reproducibility
    _persist_dataset(rows, label_map)

    if args.build_only:
        logger.info("Build-only flag set; skipping training.")
        return

    # Auto-detect a likely FYP merged file if focus not provided
    focus = args.focus_file
    if not focus:
        try:
            raw = Path('data/raw')
            candidates = []
            if raw.exists():
                for p in raw.rglob('*.pdf'):
                    name = p.name.lower()
                    if ('fyp' in name and 'merge' in name) or ('merged' in name and 'fyp' in name):
                        candidates.append(str(p))
            focus = candidates[0] if candidates else None
        except Exception:
            focus = None

    runner = TrainerRunner()
    runner.run(rows, label_map, num_epochs=args.num_epochs, focus_file=focus, focus_multiplier=max(1, args.focus_multiplier))
    logger.info("Training complete. Artifacts saved to models/section_classifier and training_results")


if __name__ == '__main__':
    main()
