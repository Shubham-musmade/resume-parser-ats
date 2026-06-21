import os
import uuid

from flask import Flask, render_template, request, redirect, url_for, flash
from werkzeug.utils import secure_filename

from main import parse_resume

############################################################
# Flask App
############################################################

app = Flask(__name__)
app.secret_key = "resume-parser-secret-key"

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
ALLOWED_EXTENSIONS = {".pdf", ".docx"}
MAX_CONTENT_LENGTH = 10 * 1024 * 1024   # 10 MB

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH


def allowed_file(filename):
    return os.path.splitext(filename)[1].lower() in ALLOWED_EXTENSIONS


############################################################
# Routes
############################################################

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/parse", methods=["POST"])
def parse():

    if "resume" not in request.files:
        flash("No file part in the request.")
        return redirect(url_for("index"))

    file = request.files["resume"]

    if not file or file.filename == "":
        flash("Please choose a resume file to upload.")
        return redirect(url_for("index"))

    if not allowed_file(file.filename):
        flash("Unsupported file type. Please upload a PDF or DOCX file.")
        return redirect(url_for("index"))

    # Save with a unique name to avoid collisions, then parse and clean up.
    ext = os.path.splitext(secure_filename(file.filename))[1].lower()
    temp_name = f"{uuid.uuid4().hex}{ext}"
    temp_path = os.path.join(app.config["UPLOAD_FOLDER"], temp_name)

    file.save(temp_path)

    jd_text = request.form.get("job_description", "")

    try:
        data = parse_resume(temp_path, jd_text=jd_text)
    except Exception as exc:
        flash(f"Could not parse the resume: {exc}")
        return redirect(url_for("index"))
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

    return render_template(
        "result.html",
        data=data,
        filename=secure_filename(file.filename),
    )


@app.errorhandler(413)
def too_large(_):
    flash("File is too large. Maximum allowed size is 10 MB.")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
