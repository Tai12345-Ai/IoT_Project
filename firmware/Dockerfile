# Môi trường biên dịch firmware (tránh cài toolchain lên máy và lỗi đường dẫn có dấu).
FROM python:3.13-slim
RUN pip install --no-cache-dir "platformio>=6.1,<7"
WORKDIR /work
CMD ["pio", "run"]
