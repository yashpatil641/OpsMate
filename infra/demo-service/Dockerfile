FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.168.4 uvicorn==0.58.0
COPY app.py /app/app.py

EXPOSE 8080
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
