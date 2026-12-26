# docker compose up                                     # the demo page, http://localhost:8501
# docker compose run --rm agent python -m tender_agent.load   # the real agent, see README
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# First only the list of packages. Then a change in the code does not install them all again.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN useradd --uid 1000 agent && mkdir -p data && chown agent data
USER agent

EXPOSE 8501
HEALTHCHECK --interval=10s --start-period=20s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health')"]
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
