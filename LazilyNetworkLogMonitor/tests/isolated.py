"""Only loaded by tests. Keep test secrets out of the actual desktop keyring."""
import vault
vault.key=lambda:b'T'*32
