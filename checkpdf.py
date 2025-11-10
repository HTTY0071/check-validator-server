"""
Сервер для проверки PDF чеков (Казахстан)
Принимает PDF через HTTP POST и возвращает результат проверки в JSON
"""

import os
import io
from flask import Flask, request, jsonify
from datetime import datetime
import fitz  # PyMuPDF
import re
from PIL import Image
from pyzbar import pyzbar

# ===============================
# === Класс проверки чеков ===
# ===============================
class CheckValidator:
    """Класс для проверки казахстанских чеков"""

    def __init__(self):
        self.expected_iin = '930326302200'
        self.expected_names = ['НАУРЫЗБАЙ', 'Чикенго', 'ЧИКЕНГО', 'Chickengo']

        self.required_fields = {
            'ИИН/БИН': r'(?:ИИН/БИН|БИН|ИИН)[\s:]*(\d{12})',
            'РНМ': r'(?:РНМ|Регистрационный номер)[\s:]*(\d+)',
            'Сумма': r'(?:Итого|ИТОГО|Сумма|ВСЕГО|Итого к оплате)[\s:]*(\d+[\s,.]?\d*)',
            'Дата': r'(\d{2}[./-]\d{2}[./-]\d{4}|\d{4}[./-]\d{2}[./-]\d{2})',
            'Время': r'(\d{2}:\d{2}(?::\d{2})?)',
        }

    # ===========================
    # === Извлечение QR-кода ===
    # ===========================
    def extract_qr_from_pdf(self, pdf_path):
        try:
            doc = fitz.open(pdf_path)
            for page_num in range(len(doc)):
                page = doc[page_num]
                image_list = page.get_images()
                for img in image_list:
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    image = Image.open(io.BytesIO(image_bytes))
                    decoded_objects = pyzbar.decode(image)
                    for obj in decoded_objects:
                        if obj.type == 'QRCODE':
                            qr_data = obj.data.decode('utf-8')
                            doc.close()
                            return qr_data
            doc.close()
            return None
        except Exception as e:
            return None

    # ===========================
    # === Извлечение текста ===
    # ===========================
    def extract_text_from_pdf(self, pdf_path):
        try:
            doc = fitz.open(pdf_path)
            text = "".join(page.get_text() for page in doc)
            doc.close()
            return text if text.strip() else None
        except Exception:
            return None

    # ===========================
    # === Парсинг QR и текста ===
    # ===========================
    def parse_qr_data(self, qr_string):
        data = {}
        if qr_string.startswith('http'):
            data['qr_url'] = qr_string
            return data
        if '&' in qr_string or '=' in qr_string:
            pairs = qr_string.split('&')
            for pair in pairs:
                if '=' in pair:
                    key, value = pair.split('=', 1)
                    data[key] = value
        return data

    def parse_check_text(self, text):
        data = {}
        for field_name, pattern in self.required_fields.items():
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                data[field_name] = match.group(1).strip()
        check_number = re.search(r'(?:Чек|ЧЕК|№|Номер)[\s#:]*(\d+)', text)
        if check_number:
            data['Номер чека'] = check_number.group(1)
        org_name = re.search(r'^([А-ЯЁ\s]{3,50})', text, re.MULTILINE)
        if org_name:
            data['Организация'] = org_name.group(1).strip()
        return data

    # ===========================
    # === Валидация данных ===
    # ===========================
    def validate_iin_bin(self, iin_bin):
        digits = re.sub(r'\D', '', iin_bin)
        return (len(digits) == 12, "OK" if len(digits) == 12 else "Должно быть 12 цифр")

    def validate_check(self, data):
        errors, warnings = [], []
        if 'ИИН/БИН' in data:
            valid, msg = self.validate_iin_bin(data['ИИН/БИН'])
            if not valid:
                errors.append(f"ИИН/БИН некорректен: {msg}")
        else:
            errors.append("ИИН/БИН не найден")
        if 'РНМ' not in data:
            errors.append("РНМ не найден")
        if 'Сумма' not in data:
            errors.append("Сумма не найдена")
        if 'Дата' not in data:
            errors.append("Дата не найдена")
        return {
            'is_valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings
        }

    # ===========================
    # === Главная проверка PDF ===
    # ===========================
    def check_pdf(self, pdf_path):
        result = {'valid': False, 'data': {}, 'qr_data': None, 'errors': [], 'warnings': []}
        qr_data = self.extract_qr_from_pdf(pdf_path)
        if qr_data:
            result['qr_data'] = qr_data
            result['data'].update(self.parse_qr_data(qr_data))
        text = self.extract_text_from_pdf(pdf_path)
        if not text:
            result['errors'].append("Не удалось извлечь текст из PDF")
            return result
        result['data'].update(self.parse_check_text(text))
        validation = self.validate_check(result['data'])
        result['valid'] = validation['is_valid']
        result['errors'].extend(validation['errors'])
        result['warnings'].extend(validation['warnings'])
        return result


# ===============================
# === Сервер Flask ===
# ===============================
app = Flask(__name__)
validator = CheckValidator()

@app.route("/upload_pdf", methods=["POST"])
def upload_pdf():
    if "file" not in request.files:
        return jsonify({"error": "PDF file not found"}), 400

    file = request.files["file"]
    filename = file.filename or f"file_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    filepath = os.path.join("/tmp", filename)
    file.save(filepath)

    # === Проверка PDF через CheckValidator ===
    result = validator.check_pdf(filepath)

    # === Удаляем временный файл после обработки ===
    os.remove(filepath)

    return jsonify(result)


if __name__ == "__main__":
    # Запуск сервера
    app.run(host="0.0.0.0", port=5000)
