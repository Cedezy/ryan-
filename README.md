# pc_blog (sample Flask blog)

This is a small sample Flask project named `pc_blog` that demonstrates a minimal blog website with templates and static assets.

Quick start (PowerShell):

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt
# Run directly with Python
python app.py
# Or use flask CLI:
$env:FLASK_APP='app.py'; flask run --reload
```

Open http://127.0.0.1:5000 in your browser.

Files of interest:
- `app.py`: Flask application and routes
- `templates/`: Jinja2 templates (`layout.html`, `index.html`, `blog.html`, `post1.html`, `post2.html`, `post3.html`)
- `static/style.css`: site styles
- `static/images/hero.svg`: hero image used on the homepage
