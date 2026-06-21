import os
import re
import json
import pdfplumber
import docx
from rapidfuzz import fuzz
from gliner import GLiNER

############################################################
# Load GLiNER model
############################################################

# Zero-shot NER model. Downloads once, then cached locally.
model = GLiNER.from_pretrained("urchade/gliner_medium-v2.1")

# Entity types we want GLiNER to find in a resume.
CANDIDATE_LABELS = [
    "person name",
    "email",
    "phone number",
    "job title",
    "organization",
    "location",
    "degree",
    "university",
    "years of experience",
]

############################################################
# Resume Section Headings
############################################################

# Maps a canonical section name -> the heading texts that introduce it.
# Used to slice the resume so each field is extracted from the right place
# (e.g. "university" only from the Education section, not from an internship
# line like "Papli Labs - IIT Delhi" under Experience).
SECTION_HEADERS = {
    "summary":        ["professional summary", "summary", "objective", "profile", "about me", "about"],
    "skills":         ["skills", "technical skills", "core skills"],
    "experience":     ["professional experience", "experience", "work experience",
                       "employment", "internship", "internships", "work history"],
    "projects":       ["projects", "personal projects", "academic projects", "project"],
    "education":      ["education", "academic background", "academics", "qualifications"],
    "competitions":   ["competitions", "achievements", "awards", "hackathons", "honors",
                       "accomplishments", "achievement"],
    "publications":   ["publications", "research papers", "research", "papers",
                       "publication", "research paper", "patents"],
    "volunteering":   ["volunteering", "volunteer experience", "volunteer", "extracurricular"],
    "certifications": ["certifications", "certificates", "licenses"],
}

############################################################
# Read Skills Database
############################################################

with open("skills.txt", "r", encoding="utf8") as f:
    SKILLS_DB = [i.strip() for i in f.readlines() if i.strip()]

############################################################
# PDF Reader
############################################################

def read_pdf(path):

    text = ""

    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"

    return text


############################################################
# DOCX Reader
############################################################

def read_docx(path):

    doc = docx.Document(path)

    return "\n".join([para.text for para in doc.paragraphs])


############################################################
# Resume Reader
############################################################

def extract_text(path):

    ext = os.path.splitext(path)[1].lower()

    if ext == ".pdf":
        return read_pdf(path)

    elif ext == ".docx":
        return read_docx(path)

    else:
        raise Exception("Only PDF and DOCX supported")


############################################################
# GLiNER Entity Extraction
############################################################

def extract_entities(text, threshold=0.5):
    """Run GLiNER over the text and group entities by label.

    GLiNER has a limited context window, so we chunk the text and
    run each chunk, then merge the results.
    """

    grouped = {label: [] for label in CANDIDATE_LABELS}
    seen = {label: set() for label in CANDIDATE_LABELS}

    chunk_size = 1500

    for start in range(0, len(text), chunk_size):

        chunk = text[start:start + chunk_size]

        entities = model.predict_entities(
            chunk, CANDIDATE_LABELS, threshold=threshold
        )

        for ent in entities:

            label = ent["label"]
            value = ent["text"].strip()
            key = value.lower()

            if value and key not in seen[label]:
                seen[label].add(key)
                grouped[label].append(value)

    return grouped


############################################################
# Email (regex fallback - more reliable than NER)
############################################################

def extract_email(text):

    pattern = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"

    m = re.search(pattern, text)

    return m.group(0) if m else None


############################################################
# Phone (regex fallback - more reliable than NER)
############################################################

def extract_phone(text):

    pattern = r"(?:\+91[-\s]?)?[6-9]\d{9}"

    m = re.search(pattern, text)

    return m.group(0) if m else None


############################################################
# Links / Portfolio (regex - NER is unreliable for URLs)
############################################################

def extract_links(text):
    """Find every URL in the resume and categorize it.

    Catches full URLs (https://...) as well as bare ones commonly
    written on resumes like 'github.com/user' or 'linkedin.com/in/user'.
    """

    # Matches optional scheme, optional www, a domain, and an optional path.
    pattern = r"(?:https?://)?(?:www\.)?[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:/[^\s,)\]]*)?"

    raw = re.findall(pattern, text)

    # Hosts/categories we recognize. Anything else falls into "portfolio".
    known = {
        "linkedin": ["linkedin.com"],
        "github": ["github.com"],
        "gitlab": ["gitlab.com"],
        "twitter": ["twitter.com", "x.com"],
        "medium": ["medium.com"],
        "behance": ["behance.net"],
        "dribbble": ["dribbble.com"],
        "leetcode": ["leetcode.com"],
        "kaggle": ["kaggle.com"],
        "stackoverflow": ["stackoverflow.com"],
    }

    links = {key: [] for key in known}
    links["portfolio"] = []   # personal sites, project demos, other links

    seen = set()

    for url in raw:

        clean = url.rstrip(".,);]").strip()

        # Skip obvious non-links (no dot at all).
        if not clean or "." not in clean:
            continue

        low = clean.lower()

        if low in seen:
            continue
        seen.add(low)

        category = None
        for key, hosts in known.items():
            if any(host in low for host in hosts):
                category = key
                break

        if category is None:
            # Catch-all bucket: only keep things that really look like links
            # (have a scheme, www, or a path) so we don't pick up tokens such
            # as "Next.js", "B.Tech", or the email domain "gmail.com".
            looks_like_link = (
                low.startswith(("http://", "https://", "www."))
                or "/" in clean
            )
            if not looks_like_link:
                continue
            category = "portfolio"

        links[category].append(clean)

    # Drop empty categories so the output stays clean.
    return {key: vals for key, vals in links.items() if vals}


############################################################
# Skills
############################################################

def extract_skills(text):

    found = set()

    text_lower = text.lower()

    for skill in SKILLS_DB:

        skill_lower = skill.lower()

        if skill_lower in text_lower:
            found.add(skill)

            continue

        # Fuzzy Match
        for word in text_lower.split():

            score = fuzz.ratio(word, skill_lower)

            if score > 92:
                found.add(skill)

    return sorted(found)


############################################################
# Section Splitter
############################################################

def split_sections(text):
    """Slice the resume into sections keyed by canonical name.

    Anything before the first recognized heading (name, contact line) goes
    into the "header" section.
    """

    sections = {"header": []}
    current = "header"

    for line in text.splitlines():

        stripped = line.strip()
        low = stripped.lower().rstrip(":")

        matched = None

        # Headings are short standalone lines; match them exactly so body
        # text containing a word like "experience" is not mistaken for one.
        if stripped and len(stripped.split()) <= 4:
            for canon, names in SECTION_HEADERS.items():
                if low in names:
                    matched = canon
                    break

        if matched:
            current = matched
            sections.setdefault(current, [])
        else:
            sections.setdefault(current, []).append(line)

    return {key: "\n".join(lines) for key, lines in sections.items()}


############################################################
# Projects
############################################################

BULLET_CHARS = ("•", "◦", "-", "*", "·", "▪", "‣")


def _is_bullet(line):
    return line.startswith(BULLET_CHARS)


def _is_tech_stack(line):
    """A tech-stack line is a short, comma-separated list of technologies.

    It does NOT end with a period (that distinguishes it from a wrapped
    sentence like 'ment, and scheduling features.').
    """
    if not line or line.endswith(".") or "," not in line:
        return False
    parts = [p.strip() for p in line.split(",")]
    return len(parts) >= 2 and all(0 < len(p.split()) <= 4 for p in parts)


def _append_wrapped(parts, text):
    """Append text, merging into the previous item if it was a wrapped line
    (PDFs split long lines and hyphenate words like 'manage-' / 'ment')."""
    if parts:
        prev = parts[-1]
        if prev.endswith("-"):
            parts[-1] = prev[:-1] + text
        else:
            parts[-1] = prev + " " + text
    else:
        parts.append(text)


def extract_projects(section_text):
    """Parse the Projects section into a list of structured projects.

    Layout per project:
        <Project Name>
        <comma-separated tech stack>      (optional)
        • bullet describing the work
        • ...

    A project title is detected as a non-bullet line whose next non-empty
    line is a tech-stack list, which reliably tells real titles apart from
    wrapped continuation lines.
    """

    items = [l.strip() for l in section_text.splitlines() if l.strip()]

    projects = []
    current = None
    i = 0

    while i < len(items):

        line = items[i]
        nxt = items[i + 1] if i + 1 < len(items) else ""

        if _is_bullet(line):
            text = line.lstrip("".join(BULLET_CHARS) + " ").strip()
            if current is not None:
                current["description"].append(text)

        elif _is_tech_stack(line) and current is not None and not current["tech_stack"]:
            current["tech_stack"] = [
                t.strip() for t in re.split(r"[,/|]", line) if t.strip()
            ]

        elif _is_tech_stack(nxt):
            # Title: the following line is this project's tech stack.
            current = {"name": line, "tech_stack": [], "description": []}
            projects.append(current)

        elif current is not None and current["description"]:
            # Wrapped continuation of the previous bullet.
            _append_wrapped(current["description"], line)

        i += 1

    return projects


############################################################
# Achievements / Publications (line-item sections)
############################################################

def extract_line_items(section_text):
    """Turn a section into a clean list of bullet / line items.

    Used for Achievements and Research Papers, where each entry is a single
    line (often bulleted) rather than a structured block. Wrapped PDF lines
    are merged back into the previous item.
    """

    items = []

    for raw in section_text.splitlines():

        line = raw.strip()
        if not line:
            continue

        if _is_bullet(line):
            text = line.lstrip("".join(BULLET_CHARS) + " ").strip()
            if text:
                items.append(text)

        elif items:
            # Wrapped continuation of the previous item.
            _append_wrapped(items, line)

        else:
            # First line with no bullet — still a valid item.
            items.append(line)

    return items


############################################################
# ATS Score
############################################################

# Very small stopword list so job-description keyword matching focuses on
# meaningful terms (skills, tools, roles) instead of filler words.
_STOPWORDS = {
    "the", "and", "for", "with", "you", "your", "are", "our", "will", "have",
    "this", "that", "from", "they", "their", "has", "was", "were", "can",
    "all", "any", "who", "but", "not", "out", "use", "using", "able", "etc",
    "must", "should", "would", "into", "such", "what", "when", "where", "how",
    "a", "an", "to", "of", "in", "on", "as", "is", "be", "or", "we", "us",
    "experience", "work", "team", "role", "job", "years", "year", "strong",
    "good", "knowledge", "skills", "ability", "looking", "candidate", "plus",
}


def _keywords(text):
    """Extract a set of meaningful lowercase keywords from text.

    Trailing punctuation (e.g. 'Flask,' or 'experience.') is stripped before
    filtering so the stopword check and matching aren't thrown off, while
    skill-relevant symbols like '+' and '#' (c++, c#) are preserved.
    """
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9+.#-]{1,}", text.lower())
    out = set()
    for w in words:
        w = w.strip(".-")
        if len(w) > 2 and w not in _STOPWORDS:
            out.add(w)
    return out


def compute_ats_score(data, full_text, jd_text=""):
    """Score how ATS-friendly the resume is, out of 100.

    The base score rewards a complete, well-structured resume (contact
    details, the core sections, skill coverage, supporting sections). If a job
    description is supplied, a keyword-match component is blended in.

    Returns a dict with the final score, a letter grade, a per-item breakdown,
    actionable suggestions, and the optional job-match percentage.
    """

    breakdown = []

    def add(label, got, maximum):
        breakdown.append({
            "label": label,
            "got": round(got, 1),
            "max": maximum,
            "ok": got >= maximum * 0.6,
        })

    # --- Contact details (30) ---
    add("Candidate name", 8 if data.get("name") else 0, 8)
    add("Email address", 8 if data.get("email") else 0, 8)
    add("Phone number", 6 if data.get("phone") else 0, 6)

    links = data.get("links") or {}
    link_pts = (4 if links.get("linkedin") else 0) + (4 if links.get("github") else 0)
    add("LinkedIn / GitHub links", link_pts, 8)

    # --- Skills coverage (20) ---
    skill_count = len(data.get("skills") or [])
    add("Skills listed", min(skill_count, 10) / 10 * 20, 20)

    # --- Experience (15) ---
    has_exp = bool(data.get("job_titles") or data.get("organizations") or data.get("experience"))
    add("Work experience", 15 if has_exp else 0, 15)

    # --- Education (12) ---
    has_edu = bool(data.get("degrees") or data.get("universities"))
    add("Education", 12 if has_edu else 0, 12)

    # --- Supporting sections (15) ---
    add("Projects", 8 if data.get("projects") else 0, 8)
    add("Achievements / awards", 4 if data.get("achievements") else 0, 4)
    add("Research papers / certifications",
        3 if (data.get("publications") or data.get("certifications")) else 0, 3)

    base_score = sum(item["got"] for item in breakdown)

    # --- Optional job-description keyword match ---
    jd_match = None
    final_score = base_score

    if jd_text and jd_text.strip():
        jd_keys = _keywords(jd_text)
        resume_keys = _keywords(full_text)
        if jd_keys:
            matched = jd_keys & resume_keys
            jd_match = {
                "percent": round(len(matched) / len(jd_keys) * 100, 1),
                "matched": sorted(matched)[:40],
                "missing": sorted(jd_keys - resume_keys)[:40],
            }
            # Blend: 70% resume quality, 30% job-description match.
            final_score = round(base_score * 0.7 + jd_match["percent"] * 0.3, 1)

    final_score = round(final_score, 1)

    # --- Grade ---
    if final_score >= 80:
        grade = "Excellent"
    elif final_score >= 60:
        grade = "Good"
    elif final_score >= 40:
        grade = "Fair"
    else:
        grade = "Needs work"

    # --- Suggestions (what to fix to raise the score) ---
    suggestions = []
    if not data.get("email"):
        suggestions.append("Add a professional email address.")
    if not data.get("phone"):
        suggestions.append("Add a contact phone number.")
    if not (links.get("linkedin") and links.get("github")):
        suggestions.append("Add LinkedIn and GitHub profile links.")
    if skill_count < 8:
        suggestions.append("List more relevant skills (aim for 8+ keywords).")
    if not has_exp:
        suggestions.append("Add a clearly labelled Experience section.")
    if not has_edu:
        suggestions.append("Add an Education section with your degree.")
    if not data.get("projects"):
        suggestions.append("Include a Projects section to showcase your work.")
    if jd_match and jd_match["missing"]:
        suggestions.append(
            "Include job-description keywords you're missing, e.g. "
            + ", ".join(jd_match["missing"][:6]) + "."
        )

    return {
        "score": final_score,
        "base_score": round(base_score, 1),
        "grade": grade,
        "breakdown": breakdown,
        "suggestions": suggestions,
        "jd_match": jd_match,
    }


############################################################
# Main Parser
############################################################

def _entities_for(section_text):
    """Run GLiNER on a section, or return empty groups if it's missing."""
    if section_text and section_text.strip():
        return extract_entities(section_text)
    return {label: [] for label in CANDIDATE_LABELS}


def parse_resume(path, jd_text=""):

    text = extract_text(path)

    sections = split_sections(text)

    # Whole-document pass: reliable for name and as a fallback.
    ents = extract_entities(text)

    # Section-scoped passes so each field comes from the right place.
    edu_ents = _entities_for(sections.get("education", ""))
    exp_ents = _entities_for(sections.get("experience", ""))

    # Name: first person GLiNER finds (top of resume usually wins).
    name = ents["person name"][0] if ents["person name"] else None

    # Experience years: prefer the summary/whole-text mention (e.g. "3+ years").
    experience = ents["years of experience"]

    data = {

        "name": name,

        "email": extract_email(text) or (ents["email"][0] if ents["email"] else None),

        "phone": extract_phone(text) or (ents["phone number"][0] if ents["phone number"] else None),

        "links": extract_links(text),

        # From the Experience section only.
        "job_titles": exp_ents["job title"],

        "organizations": exp_ents["organization"],

        "experience": experience,

        # From the Education section only (keeps internship orgs like "IIT
        # Delhi" out of universities).
        "degrees": edu_ents["degree"],

        "universities": edu_ents["university"],

        # Structured projects parsed from the Projects section.
        "projects": extract_projects(sections.get("projects", "")),

        # Achievements / awards and research papers as line items.
        "achievements": extract_line_items(sections.get("competitions", "")),

        "publications": extract_line_items(sections.get("publications", "")),

        "certifications": extract_line_items(sections.get("certifications", "")),

        "locations": ents["location"],

        "skills": extract_skills(text),

        "raw_text": text[:1000]
    }

    # ATS score (and optional job-description match) over the full text.
    data["ats"] = compute_ats_score(data, text, jd_text)

    return data


############################################################
# Main
############################################################

if __name__ == "__main__":

    resume_path = input("Enter Resume Path [default: sample_resume.pdf] : ").strip()

    if not resume_path:
        resume_path = "sample_resume.pdf"

    result = parse_resume(resume_path)

    print("\n")
    print("=" * 70)
    print(json.dumps(result, indent=4))
