import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="sb_test_")
os.environ["SKILLBRIDGE_FAKE_MODELS"] = "true"
os.environ["RAG_DATA_DIR"] = _tmp
os.environ["ALLOW_WEB_INGEST"] = "false"

import io
import pytest

RESUME = """Aarav Sharma
B.Tech Computer Science | aarav@example.com

SKILLS
Languages: Java, Python, JavaScript
Web: React, Node.js, Express.js, HTML, CSS
Databases: MongoDB, SQL
Tools: Git, Docker

PROJECTS
Chat App - Built a real-time chat application using React, Node.js, Express.js and MongoDB with JWT authentication.
Expense Tracker - REST API with Express.js and MongoDB, deployed with Docker. Wrote unit tests with Jest.

EXPERIENCE
Web Development Intern, Acme Corp (Jun 2025 - Aug 2025)
Built React dashboards and REST APIs using Node.js; wrote SQL queries for reports. Used Git for collaboration.

EDUCATION
B.Tech in Computer Science, Test University, 2026, CGPA 8.4

ACHIEVEMENTS
Solved 150 problems on LeetCode. Won a college hackathon.
"""


@pytest.fixture(scope="session")
def resume_text():
    return RESUME


@pytest.fixture(scope="session")
def resume_pdf():
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in RESUME.splitlines():
        c.drawString(40, y, line[:110])
        y -= 14
    c.save()
    return buf.getvalue()
