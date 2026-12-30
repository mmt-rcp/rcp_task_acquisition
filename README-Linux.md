
Allow to execute usb-reset with sudo without using password:

Put following content into `/etc/sudoers.d/rcp_usb_reset`

```
rcp ALL=(root) NOPASSWD: /usr/bin/usbreset
```
