FROM mambaorg/micromamba:1.5.10

WORKDIR /app

# Install the full conda-forge environment into the base env
COPY --chown=$MAMBA_USER:$MAMBA_USER environment.yml /tmp/environment.yml
RUN micromamba install -y -n base -f /tmp/environment.yml && \
    micromamba clean --all --yes

# Activate the env for all subsequent RUN/CMD
ARG MAMBA_DOCKERFILE_ACTIVATE=1

# conda-forge pulp has no bundled CBC and a relative PulpCbcPath: point PULP_CBC_CMD to coincbc's binary
RUN sed -i 's|^PulpCbcPath = .*|PulpCbcPath = /opt/conda/bin/cbc|' \
    /opt/conda/lib/python3.11/site-packages/pulp/pulp.cfg.linux
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg

COPY --chown=$MAMBA_USER:$MAMBA_USER . /app

EXPOSE 8501 8888

CMD ["streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501"]
