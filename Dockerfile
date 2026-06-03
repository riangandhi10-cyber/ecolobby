FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt server.py index.html meme_soundboard.html street_racer.html \
     config.js ecolobby-brand.json logo.png render.yaml ./
COPY sounds/ sounds/
RUN pip install --no-cache-dir -r requirements.txt
RUN mkdir -p uploads logs
ENV PORT=10000
EXPOSE 10000
CMD ["python", "server.py"]
