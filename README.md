# 📄 Smart Resume Parser & ATS Scorer

> An interactive **Flask** web app that reads a candidate's resume (PDF or DOCX),
> extracts the key details into a clean profile, and scores how **ATS-friendly**
> it is — with optional job-description keyword matching.

<p align="center">
  <img alt="Python"  src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white">
  <img alt="Flask"   src="https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white">
  <img alt="GLiNER"  src="https://img.shields.io/badge/NER-GLiNER-6366F1">
  <img alt="License" src="https://img.shields.io/badge/License-MIT-green">
</p>

---

## ✨ Features

- **🖱️ Drag-and-drop upload** — drop a PDF or DOCX (up to 10 MB) and parse it in seconds.
- **🧠 Zero-shot extraction** — powered by [GLiNER](https://github.com/urchade/GLiNER),
  so it finds entities (name, job titles, universities, …) without any model retraining.
- **🗂️ Section-aware parsing** — the resume is split into its real sections
  (Education, Experience, Projects, Achievements, Research Papers …) so every field
  is pulled from the right place.
- **🎯 ATS Score (out of 100)** — rates how complete and ATS-parseable the resume is,
  with a visual score ring, a per-signal breakdown, and concrete improvement tips.
- **🔍 Job-description matching** — paste a JD to get a **keyword match %**, plus the
  keywords you already have vs. the ones you're missing.
- **📋 Clean candidate profile** — contact info, links, skills, experience, education,
  projects, research papers, achievements, and certifications, nicely laid out.

---

## 🧮 What goes into the ATS score?

The **base score** (always shown) rewards a complete, machine-readable resume:

| Signal | Points |
| --- | :---: |
| Candidate name | 8 |
| Email address | 8 |
| Phone number | 6 |
| LinkedIn / GitHub links | 8 |
| Skills coverage (scaled) | 20 |
| Work experience | 15 |
| Education | 12 |
| Projects | 8 |
| Achievements / awards | 4 |
| Research papers / certifications | 3 |

When a **job description** is provided, a keyword-match component is blended in:

```
final score = 70% × resume quality  +  30% × job-description match
```

The result is graded **Excellent (80+) · Good (60+) · Fair (40+) · Needs work**.

---

## 🛠️ Tech Stack

| Layer | Tooling |
| --- | --- |
| Web framework | Flask + Jinja2 templates |
| NER / extraction | GLiNER (`urchade/gliner_medium-v2.1`) |
| Document reading | pdfplumber (PDF), python-docx (DOCX) |
| Skill matching | RapidFuzz fuzzy matching against a skills database |
| Frontend | Vanilla HTML/CSS/JS (no build step) |

---

## 🚀 Getting Started

### 1. Clone the repo

```bash
git clone https://github.com/Shubham-musmade/smart-resume-parser.git
cd smart-resume-parser
```

### 2. Create a virtual environment & install dependencies

```bash
python3 -m venv env
source env/bin/activate        # Windows: env\Scripts\activate
pip install -r requirements.txt
```

> ℹ️ The first run downloads the GLiNER model (~500 MB) and caches it locally,
> so the very first parse takes a little longer.

### 3. Run the web app

```bash
python app.py
```

Open **http://127.0.0.1:5000**, upload a resume, optionally paste a job description,
and click **Parse & Score Resume**.

### CLI mode (optional)

Prefer the terminal? The parser also runs standalone and prints JSON:

```bash
python main.py
# Enter Resume Path [default: sample_resume.pdf] :
```

---

## 📁 Project Structure

```
.
├── app.py                # Flask routes: upload, parse, score
├── main.py               # Resume parsing + ATS scoring logic
├── skills.txt            # Skills database for keyword matching
├── requirements.txt      # Python dependencies
├── sample_resume.pdf     # Example resume for quick testing
└── templates/
    ├── base.html         # Shared layout & styling
    ├── index.html        # Upload page (drag-drop + JD box)
    └── result.html       # Parsed profile + ATS score
```

---

## ⚙️ How It Works

1. **Read** — `pdfplumber` / `python-docx` extract raw text from the file.
2. **Split** — the text is sliced into canonical sections by matching heading lines.
3. **Extract** — GLiNER runs over the whole document and over individual sections
   (so a university in Education isn't confused with an internship org in Experience).
   Email, phone, and links use regex for reliability.
4. **Match skills** — each term in `skills.txt` is matched exactly or fuzzily (RapidFuzz).
5. **Score** — `compute_ats_score()` grades completeness and, if a JD is given,
   keyword overlap, then returns a breakdown, suggestions, and the final score.
6. **Render** — Flask passes the structured data to Jinja templates.

---

## 🗺️ Roadmap

- [ ] Export the parsed profile as JSON / PDF
- [ ] Batch upload & ranking of multiple resumes against one JD
- [ ] Per-section ATS suggestions powered by an LLM

---

## 📜 License

Released under the [MIT License](LICENSE).

---

<p align="center">Built with ❤️ using Flask & GLiNER</p>
