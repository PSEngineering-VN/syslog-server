FROM python:3.12-slim

WORKDIR /app
COPY syslog_core.py templates.py syslog_server.py ./

VOLUME ["/data"]
EXPOSE 80

CMD ["python3", "syslog_server.py", "--mode", "hub", "--http-port", "80", "--data-dir", "/data"]
