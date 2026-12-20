FROM nodered/node-red:latest

WORKDIR /usr/src/node-red

RUN npm install --unsafe-perm --no-update-notifier --no-fund --only=production \
    @flowfuse/node-red-dashboard
