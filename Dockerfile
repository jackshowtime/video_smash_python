FROM python:3.10 as python-base
RUN mkdir /clip
WORKDIR  /clip
COPY pyproject.toml /clip
RUN pip3 install poetry
RUN poetry config virtualenvs.create false
RUN poetry install
COPY . .
CMD gunicorn -b 0.0.0.0:5000 -t 60 -k gthread --threads 8 -w 1  --log-level=info main:app]