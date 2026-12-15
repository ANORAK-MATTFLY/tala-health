"""Entry point of the packaged server. Here rather than in `tala`, where PyInstaller would mistake its folder for a
Django project to import."""
from tala.api.standalone import main

main()
