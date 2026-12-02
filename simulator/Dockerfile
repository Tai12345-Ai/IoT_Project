FROM python:3.13-slim
WORKDIR /sim
RUN pip install --no-cache-dir "paho-mqtt>=2.1,<3"
COPY *.py ./
ENV PYTHONUNBUFFERED=1
CMD ["python", "run.py"]
