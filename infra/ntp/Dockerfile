FROM alpine:3.20
RUN apk add --no-cache chrony
RUN printf 'pool pool.ntp.org iburst\nlocal stratum 10\nallow all\n' > /etc/chrony/chrony.conf
# -x: chỉ phục vụ giờ, không chỉnh đồng hồ máy chủ
CMD ["chronyd", "-d", "-x", "-f", "/etc/chrony/chrony.conf"]
