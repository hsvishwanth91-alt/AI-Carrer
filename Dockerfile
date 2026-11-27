FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p database logs uploads
# Backend on 8000, Streamlit UI on 8501. Secrets come from environment variables, never from the image.
ENV BACKEND_HOST=0.0.0.0 API_BASE_URL=http://127.0.0.1:8000
EXPOSE 8000 8501
CMD ["python", "run.py"]
