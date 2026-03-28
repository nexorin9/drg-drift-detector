# DRG Pre-Grouping and Grouping Drift Early Warning System

## Subtitle: Clinical Medical Record Front Page Grouping Prediction and Coding Suggestion Assistant

## Project Overview

DRG (Diagnosis Related Groups) is the core tool of medical insurance payment reform. This system aims to help clinical doctors use AI to predict the DRG grouping result of a case in real time before submitting the medical record front page, compare it with the doctor's "expected grouping", issue early warnings for "grouping drift" (when actual grouping does not match the expected), and provide coding suggestions based on diagnoses and procedures to help doctors adjust before discharge and avoid low-weight groupings.

## Core Features

- **DRG Pre-Grouping**: Real-time DRG grouping prediction based on ICD-10 diagnosis codes and ICD-9-CM-3 procedure codes
- **Grouping Drift Detection**: Compare doctor's expected grouping with system predicted grouping to identify risks such as missing or incorrect coding
- **Coding Suggestions**: AI-assisted generation of coding adjustment suggestions to help optimize grouping weight
- **Batch Analysis**: CLI tool supports batch processing of case data to generate summary reports
- **Web Search**: Supports fuzzy search for DRG codes, viewing grouping rules and weights

## Technical Architecture

- **Backend**: Python + FastAPI
- **AI Capabilities**: OpenAI / Claude API (optional; enables intelligent coding suggestions when enabled)
- **Data**: Local JSON files storing DRG grouping rules, MCC/CC matrices
- **Deployment**: Supports Docker containerized deployment

## Use Cases

1. **Clinical Doctors**: Check medical record front page coding before discharge, predict DRG grouping, avoid low weights
2. **Medical Records Room**: Batch review cases, identify grouping drift risks
3. **Medical Insurance Office**: Analyze hospital-wide drift trends, optimize coding training direction
4. **Information科**: Integrate into HIS system, provide real-time grouping prediction API

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
