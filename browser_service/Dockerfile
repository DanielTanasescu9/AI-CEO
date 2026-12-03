# The Playwright and Python package versions MUST match to locate Chromium.
# This upstream browser image is a development component, not a hostile-code.
# containment proof. Deploy only behind the internal proxy network.
FROM mcr.microsoft.com/playwright/python:v1.64.1-noble
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/home/pwuser
RUN python -m pip install --no-cache-dir 'playwright==1.64.1' 'fastapi==0.128.2' 'uvicorn==0.48.0' 'pydantic==2.12.5'
WORKDIR /srv
COPY browser_service /srv/browser_service
RUN mkdir -p /home/pwuser/.cache && chown -R pwuser:pwuser /home/pwuser
USER pwuser
EXPOSE 8086
CMD ["python", "-m", "uvicorn", "browser_service.server:app", "--host", "0.0.0.0", "--port", "8086", "--workers", "1", "--no-access-log"]
