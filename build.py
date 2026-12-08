"""Build the site: compute stats, then inject them into the page template -> site/index.html."""
import subprocess, sys, pathlib
subprocess.run([sys.executable, "compute.py", "site_data.json"], check=True)
data = pathlib.Path("site_data.json").read_text().replace("</", "<\\/")
page = pathlib.Path("site_template.html").read_text().replace("__DATA__", data)
out = pathlib.Path("site"); out.mkdir(exist_ok=True)
(out / "index.html").write_text(page)
(out / "CNAME").write_text("officialreview.com\n")
print("Built site/index.html")
