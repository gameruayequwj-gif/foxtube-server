FROM python:3.11-slim
RUN apt-get update && apt-get install -y ffmpeg curl unzip && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://deno.land | DENO_INSTALL=/usr/local sh
RUN pip install --no-cache-dir yt-dlp
WORKDIR /app
COPY servidor_foxtube.py .
EXPOSE 10000
CMD ["python", "servidor_foxtube.py"]
