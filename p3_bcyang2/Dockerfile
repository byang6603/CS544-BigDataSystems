FROM ubuntu:24.04
RUN apt-get update && apt-get install -y python3 python3-pip curl software-properties-common git
RUN add-apt-repository -y ppa:deadsnakes/ppa && apt-get update && apt-get install -y python3.13 python3.13-nogil python3.13-dev

RUN curl https://bootstrap.pypa.io/get-pip.py -o get-pip.py
RUN python3.13 get-pip.py --ignore-installed && python3.13-nogil get-pip.py --ignore-installed

COPY requirements-dev.txt /tmp/requirements.txt
RUN python3.13 -m pip install -r /tmp/requirements.txt --break-system-packages
RUN python3.13-nogil -m pip install -r /tmp/requirements.txt --break-system-packages
RUN python3.13 -m pip install pytest --break-system-packages
RUN python3.13 -m pip install matplotlib pandas --break-system-packages
RUN python3.13-nogil -m pip install matplotlib pandas --break-system-packages

COPY app/ /app/

WORKDIR /app
