# 📘 Project Document: AI-Powered SRS/SDS Grammar & Structure Checker

## 🧠 Overview

**Project Title**: Grammarly-like SRS/SDS Structure & Grammar Checker
**Objective**: Build an offline tool inside **VS Code using GitHub Copilot** that functions like Grammarly, specifically trained to analyze Software Requirements Specification (SRS) and Software Design Specification (SDS) documents. The system will use fine-tuned LLMs to enforce compliance with a **university-specific format**, offering real-time grammar and structure suggestions. It will rely only on **offline libraries and local inference**, with no external APIs.
**Timeline**: Complete MVP in 3 days.
**Target Users**: Students writing software documentation, professors evaluating submission structure.

---

## 🚀 Full End-to-End Startup Guide (For AI Developers / Copilot)

### 📦 External Tools/Dependencies Required:

* Visual Studio Code (latest)
* GitHub Copilot Extension
* Python 3.10+
* [LanguageTool JAR file](https://languagetool.org/download/) for offline grammar checking
* HuggingFace Transformers (installed locally)
* CUDA-compatible GPU (recommended, optional for training speed)

---

## 🔧 Step-by-Step Guide: Building the Application from Raw SRS/SDS PDFs

### 📂 Step 1: Organize Your Dataset

1. Place all your SRS and SDS PDFs in `data/raw/` folder.
2. Create a `data/cleaned/` folder to store processed JSON files.

### 📄 Step 2: Parse and Clean Documents

* Use **PyMuPDF** to extract text from PDFs:

```python
import fitz  # PyMuPDF
with fitz.open('data/raw/sample_srs.pdf') as doc:
    text = "\n".join(page.get_text() for page in doc)
```

* Clean the output: remove headers, footers, formatting artifacts, and lowercase the text.
* Use regular expressions or keywords to split the document into logical sections.
* Save section-wise outputs as structured JSON objects.

### 🏷️ Step 3: Annotate & Label the Dataset

* Assign clear labels to each section: Purpose, Scope, FR, NFR, etc.
* Format:

```json
{
  "text": "The system shall allow...",
  "label": "Functional Requirements"
}
```

* Merge all labeled entries into a single `.jsonl` or `.csv` file for training.

### 🧠 Step 4: Fine-Tune a Transformer Classifier (Offline)

* Load a base model (e.g., `distilbert-base-uncased`) from HuggingFace.
* Use LoRA for parameter-efficient fine-tuning (via `peft` library).
* Sample config:

```python
LoraConfig(
  r=8,
  lora_alpha=32,
  target_modules=["q_lin", "v_lin"],
  lora_dropout=0.1,
  task_type="SEQ_CLS"
)
```

* Save the trained model to `models/fine_tuned_model/`

### 🧪 Step 5: Sentence Embedding Engine

* Use `sentence-transformers` locally to generate sentence embeddings.
* Store precomputed embeddings in `embeddings/reference.pkl`.
* Compare cosine similarity between test and reference sections to assess structure.

### ✏️ Step 6: Grammar Checking (Offline)

* Download and configure LanguageTool server for local usage.
* Connect with `language_tool_python` pointing to the local JAR:

```python
import language_tool_python
tool = language_tool_python.LanguageTool(public_api=False)
```

### 🧰 Step 7: Core Processing Logic (`processor.py`)

* Combine grammar checker, section classifier, and similarity engine.
* Define key functions:

  * `classify_sections(text)`
  * `check_grammar(text)`
  * `match_similarity(section_embedding)`

### 🖥️ Step 8: Build Interactive Streamlit UI

* UI in `app.py` should include:

  * File upload
  * Parsed section editor
  * Sidebar for grammar/similarity feedback
  * Download annotated report (PDF/DOCX)

### 🧪 Step 9: Testing Phase

* Validate with multiple documents.
* Check detection accuracy of:

  * Section classification
  * Grammar flags
  * Missing/extra/misplaced structure

### 📤 Step 10: Export Annotated Feedback

* Highlight or comment grammar & structure issues using:

  * `python-docx` for DOCX exports
  * `fitz` (PyMuPDF) for PDF annotation

---

## 🤖 GitHub Copilot Usage Tips

* Use clear comment prompts:

```python
# Write a regex to detect 'Functional Requirements' sections
# Suggest grammar corrections using offline LanguageTool
# Classify section text using a fine-tuned DistilBERT model
# Compare section content to reference embeddings
```

* Guide Copilot with context-based file layout and pre-filled docstrings.

---

## ✅ Requirements File Sample

```text
transformers
sentence-transformers
streamlit
PyMuPDF
python-docx
language_tool_python
torch
scikit-learn
pandas
peft
```

### 🔗 External Setup Checklist (Manual)

| Tool            | Action Required                           |
| --------------- | ----------------------------------------- |
| LanguageTool    | Download JAR, run local server            |
| HuggingFace     | Download base models before going offline |
| VS Code Copilot | Install extension & sign in with GitHub   |
| CUDA Drivers    | (Optional) For faster fine-tuning         |
| Python venv     | Set up and activate virtual environment   |
