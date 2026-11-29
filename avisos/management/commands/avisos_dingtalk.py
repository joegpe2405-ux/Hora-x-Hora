"""Avisos a DingTalk a mano.

  manage.py avisos_dingtalk --ver        muestra el reporte de la última hora (no envía nada)
  manage.py avisos_dingtalk --prueba     manda el mensaje de prueba a cada robot activo
  manage.py avisos_dingtalk --revisar    manda lo que toque en este momento (lo mismo que hace la plataforma sola)
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from avisos import programador
from avisos.models import RobotDingTalk


class Command(BaseCommand):
    help = "Reportes de cada hora a DingTalk: ver, probar o mandar lo pendiente."

    def add_arguments(self, parser):
        g = parser.add_mutually_exclusive_group(required=True)
        g.add_argument("--ver", action="store_true")
        g.add_argument("--prueba", action="store_true")
        g.add_argument("--revisar", action="store_true")

    def handle(self, *args, ver=False, prueba=False, revisar=False, **opciones):
        if revisar:
            for r in programador.revisar():
                self.stdout.write(f"{'OK ' if r.ok else 'ERROR'} {r}: {r.respuesta}")
            return
        robots = RobotDingTalk.objects.filter(activo=True)
        if not robots:
            self.stdout.write("No hay robots activos (Administración → General: avisos a DingTalk).")
        for robot in robots:
            if ver:
                for reporte in robot.reportes:
                    rep = programador.armar(robot, reporte, timezone.localtime(timezone.now()))
                    self.stdout.write(f"--- {robot} · {rep.titulo}\n{rep.texto}\n")
            else:
                ok, respuesta = programador.prueba(robot)
                self.stdout.write(f"{'OK ' if ok else 'ERROR'} {robot}: {respuesta}")
