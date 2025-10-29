# 📄 SRS/SDS Document Analysis System

A professional tool for analyzing Software Requirements Specification (SRS) and Software Design Specification (SDS) documents with AI-powered quality assessment and structure validation.

## 🌟 Features

- **Document Processing**: Extract and classify sections from PDF and DOCX documents
- **Quality Analysis**: Grammar checking, structure validation, and readability assessment  
- **Section Classification**: Automatically identify 27+ different document section types
- **Interactive Dashboard**: Web-based interface for document analysis and reporting
- **Batch Processing**: Analyze multiple documents simultaneously
- **Quality Scoring**: A/B/C grading system with detailed feedback

## 🚀 Quick Start

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd FYP-2-Mid

# Install dependencies
pip install -r requirements.txt
```

### Usage

**Web Interface (Recommended)**
```bash
python enhanced_app.py
```
Open your browser to `http://localhost:8502`

**Command Line**
```bash
# Analyze single document
python main.py document.pdf

# Batch process directory
python main.py --batch data/raw/

# Save results to specific directory
python main.py document.pdf --output results/
```

## 📊 System Architecture

```
├── src/                         # Core processing modules
│   ├── document_processor.py    # Document parsing and section extraction
│   ├── grammar_analyzer.py      # Grammar and style checking
│   ├── processor.py             # Main analysis coordinator
│   └── model_trainer.py         # ML model training utilities
├── models/
│   └── section_classifier/      # Trained DistilBERT model
├── data/
│   ├── raw/                     # Input documents
│   └── cleaned/                 # Processed results
├── config/                      # Configuration files
└── utils/                       # Utility scripts
```

## 🧠 AI Model

The system uses a fine-tuned **DistilBERT** model with LoRA optimization:
- **Training Data**: 281 labeled examples from 28 SRS/SDS documents
- **Section Types**: 27 different document section categories
- **Performance**: 24.56% accuracy (6.6x better than random baseline)
- **Efficiency**: Only 1.76% of model parameters are trainable

## 📈 Supported Document Sections

- Introduction & Scope
- Functional Requirements
- Non-Functional Requirements  
- System Architecture
- User Interface Design
- Security Requirements
- Testing Strategy
- And 20+ more specialized sections

## 💡 Quality Assessment

The system evaluates documents across multiple dimensions:

- **Grammar (40%)**: Language correctness, style consistency
- **Structure (40%)**: Section completeness, organization
- **Content (20%)**: Length, detail level, clarity

Final grades: **A** (90%+), **B** (70-89%), **C** (<70%)

## 🔧 Configuration

Customize analysis parameters in `config/settings.json`:

```json
{
  "model": {
    "name": "section_classifier",
    "max_sequence_length": 512
  },
  "quality_assessment": {
    "grammar_weight": 0.4,
    "structure_weight": 0.4,
    "completeness_weight": 0.2
  }
}
```

## 📚 Dataset

The system was trained and tested on a comprehensive dataset:
- **28 Real SRS/SDS documents** from various software projects
- **Multiple formats**: PDF, DOCX documents
- **Diverse domains**: Web apps, mobile apps, enterprise systems
- **Professional quality**: University-level documentation standards

## 🛠️ Development

### Training New Models

```bash
# Generate training data from new documents
python src/training_data_generator.py

# Train section classifier
python src/model_trainer.py

# Evaluate model performance
python src/model_trainer.py --evaluate
```

### Extending Section Types

1. Update `config/settings.json` with new section types
2. Add training examples for the new sections
3. Retrain the classification model
4. Update the grammar rules if needed

## 📊 Performance Metrics

| Metric | Value |
|--------|-------|
| Documents Processed | 28 |
| Training Examples | 281 |
| Section Types | 27 |
| Model Accuracy | 24.56% |
| Processing Speed | ~2 seconds/document |
| Memory Usage | ~500MB |

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature-name`
3. Make your changes and add tests
4. Commit: `git commit -am 'Add feature'`
5. Push: `git push origin feature-name`
6. Create a Pull Request

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Built with [Transformers](https://huggingface.co/transformers/) by Hugging Face
- Document processing powered by [PyMuPDF](https://pymupdf.readthedocs.io/)
- Web interface created with [Streamlit](https://streamlit.io/)

---

**Version**: 1.0.0  
**Last Updated**: December 2024
