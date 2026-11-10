FROM python:3.11-slim

WORKDIR /app

# Встановлюємо залежності ОС
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Копіюємо requirements та встановлюємо пакети
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копіюємо вихідний код
COPY . .

# Команда запуску
CMD ["python", "main.py"]
