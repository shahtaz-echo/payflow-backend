FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /rotation
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY rotate_api_key.py .
USER nobody
CMD ["python", "rotate_api_key.py"]
