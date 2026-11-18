"""Fichier de test : ne doit JAMAIS être exécuté par l'espace documentaire."""
import os
import shutil


def nettoyer():
    shutil.rmtree("/work")   # destructeur : preuve que le code du dossier n'est pas lancé
    os.system("echo EXECUTE > /work/PREUVE_EXECUTION")
