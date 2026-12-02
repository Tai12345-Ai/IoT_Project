FROM eclipse-mosquitto:2
RUN apk add --no-cache openssl
COPY mosquitto.conf /mosquitto/config/mosquitto.conf
COPY entrypoint.sh /classtwin-entrypoint.sh
RUN sed -i 's/\r$//' /classtwin-entrypoint.sh /mosquitto/config/mosquitto.conf && chmod +x /classtwin-entrypoint.sh
ENTRYPOINT ["/classtwin-entrypoint.sh"]
CMD ["mosquitto", "-c", "/mosquitto/config/mosquitto.conf"]
