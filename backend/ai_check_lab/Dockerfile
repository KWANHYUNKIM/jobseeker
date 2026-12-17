FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1
COPY pyproject.toml .
COPY app/ app/
COPY ai_check_lab/ ai_check_lab/
RUN pip install --no-cache-dir . "confluent-kafka>=2.6,<3"
ENTRYPOINT ["python","-m","ai_check_lab.worker"]
