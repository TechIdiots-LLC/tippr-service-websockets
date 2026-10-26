tippr-service-websockets
========================

Websockets for [tippr](https://github.com/TechIdiots-LLC/tippr): live
comments, vote counts and other updates pushed to open pages.

This is tippr's maintained fork of reddit's
[reddit-service-websockets](https://github.com/reddit-archive/reddit-service-websockets),
ported to Python 3 and tippr's
[baseplate fork](https://github.com/TechIdiots-LLC/tippr-baseplate.py), with
AMQP through py-amqp instead of haigha. The Python package keeps its original
name (`reddit_service_websockets`) so existing configs keep working. tippr's
installer clones and installs this repository (`TIPPR_WEBSOCKETS_REPO`) and
runs it as `tippr-websockets.service`.

This service is primarily aimed at broadcasting messages to clients. It can
also optionally report to the backend when clients connect or disconnect. All
communication with other backend services is mediated by an AMQP broker
(RabbitMQ).

### Usage

Applications using this service are in charge of managing authorization. The
service validates that incoming requests were authorized by the main
application using a message authentication code. The path portion of a
websocket request indicates which message "namespace" the socket will receive.

Messages are sent to the service via an AMQP [fan out
exchange](http://www.rabbitmq.com/tutorials/amqp-concepts.html#exchanges).
Each worker process binds to the exchange and will receive all messages sent to
it. Messages are dispatched to appropriate websocket clients by mapping the
message's routing key to the socket namespace specified in the websocket
request.

If configured to do so, the service will also insert connect/disconnect
messages onto a topic exchange in AMQP.

### Testing and Development

There are two Docker images provided for development and testing.

* `Dockerfile`: A Docker image definition for running a local version of the service.
* `Dockerfile.test`: A Docker image definition for running tests.

```
# Exposes websocket service at 127.0.0.1:9090
docker build . -t ws-server -f Dockerfile  && docker run --rm -p 9090:9090 ws-server

# Run code tests
docker build . -t ws-tests -f Dockerfile.test  && docker run ws-tests
```

### Further reading

The client and server code that talks to this service is in tippr:

* [r2/r2/lib/websockets.py](https://github.com/TechIdiots-LLC/tippr/blob/master/r2/r2/lib/websockets.py)
* [r2/r2/public/static/js/websocket.js](https://github.com/TechIdiots-LLC/tippr/blob/master/r2/r2/public/static/js/websocket.js)

### License and credit

BSD 3-clause ([LICENSE](LICENSE)). Original code © reddit Inc.; changes since
the fork by TechIdiots LLC.
