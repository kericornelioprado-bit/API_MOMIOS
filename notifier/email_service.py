import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os
from typing import List, Dict, Any
from quality.validator import ValidationResult
from verifier.schedule_check import VolumeStatus

class EmailService:
    def __init__(self, smtp_server: str, smtp_port: int, smtp_user: str, smtp_pass: str, recipient: str):
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user
        self.smtp_pass = smtp_pass
        self.recipient = recipient

    def send_report(self, 
                    valid_count: int, 
                    quarantine_count: int, 
                    errors: List[str], 
                    volume_status: VolumeStatus,
                    duration: str):
        """
        Envía el reporte final de ejecución.
        """
        status_icon = "✅"
        subject_prefix = "Snapshot OK"
        
        if volume_status.status == "DEGRADED":
            status_icon = "⚠️"
            subject_prefix = "[WARNING] Scrape Degradado"
        elif quarantine_count > (valid_count + quarantine_count) * 0.2:
            status_icon = "⚠️"
            subject_prefix = "[WARNING] Alta Cuarentena"
        
        subject = f"[API MOMIOS] {status_icon} {subject_prefix} — {len(errors)} errores parciales"
        
        body = f"""
        # REPORTE DE EJECUCIÓN - {status_icon}
        
        ## Métricas Generales
        - Registros Válidos: {valid_count}
        - Registros en Cuarentena: {quarantine_count}
        - Duración Total: {duration}
        
        ## Estatus de Volumen (vs Schedule)
        - Estatus Final: {volume_status.status}
        """
        
        for sport, details in volume_status.details.items():
            body += f"\n- {sport.upper()}: {details['scraped']}/{details['expected']} juegos ({details['pct']}%) - {details['status']}"

        if errors:
            body += f"\n\n## Errores Parciales ({len(errors)})\n"
            for err in errors[:10]: # Limitar a los 10 primeros
                body += f"- {err}\n"
            if len(errors) > 10:
                body += f"... y {len(errors) - 10} errores más."

        self._send_email(subject, body)

    def send_critical_error(self, exception_type: str, stacktrace: str):
        """
        Envía alerta de fallo crítico catastrófico.
        """
        subject = f"[API MOMIOS] 🔴 CRITICAL - Fallo en Scraper"
        body = f"""
        # FALLO CRÍTICO EN SCRAPER
        
        ## Tipo de Excepción
        {exception_type}
        
        ## Stacktrace
        {stacktrace}
        
        *Revisa la consola de Cloud Run para más detalles.*
        """
        self._send_email(subject, body)

    def _send_email(self, subject: str, body: str):
        msg = MIMEMultipart()
        msg['From'] = self.smtp_user
        msg['To'] = self.recipient
        msg['Subject'] = subject
        
        msg.attach(MIMEText(body, 'plain'))
        
        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.smtp_user, self.smtp_pass)
                server.send_message(msg)
            print("Email enviado exitosamente.")
        except Exception as e:
            print(f"Error enviando email: {e}")
