
import os
import io
from flask import Flask, request, jsonify
from datetime import datetime
import fitz  # PyMuPDF
import re
from PIL import Image
from pyzbar import pyzbar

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

    def extract_qr_from_pdf(self, pdf_path):
        doc = None
        try:
            doc = fitz.open(pdf_path)
            for page_num in range(len(doc)):
                page = doc[page_num]
                image_list = page.get_images(full=True)
                for img in image_list:
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    image = Image.open(io.BytesIO(image_bytes))
                    decoded_objects = pyzbar.decode(image)
                    for obj in decoded_objects:
                        if obj.type == 'QRCODE':
                            return obj.data.decode('utf-8', errors='ignore')
            return None
        except Exception as e:
            print(f"Ошибка при извлечении QR-кода: {e}")
            return None
        finally:
            if doc:
                doc.close()

    def extract_text_from_pdf(self, pdf_path):
        doc = None
        try:
            doc = fitz.open(pdf_path)
            text = ""
            for page in doc:
                text += page.get_text()
            return text.strip() if text.strip() else None
        except Exception as e:
            print(f"Ошибка при извлечении текста: {e}")
            return None
        finally:
            if doc:
                doc.close()

    def parse_qr_data(self, qr_string):
        data = {}
        if not qr_string:
            return data
        if qr_string.startswith('http'):
            data['qr_url'] = qr_string
            if '?' in qr_string:
                params_part = qr_string.split('?', 1)[1]
                for pair in params_part.split('&'):
                    if '=' in pair:
                        key, value = pair.split('=', 1)
                        data[key] = value
            return data
        if '&' in qr_string or '=' in qr_string:
            for pair in qr_string.split('&'):
                if '=' in pair:
                    key, value = pair.split('=', 1)
                    data[key] = value
        return data

    def parse_check_text(self, text):
        data = {}
        if not text:
            return data
        for field_name, pattern in self.required_fields.items():
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                data[field_name] = match.group(1).strip()
        check_number = re.search(r'(?:Чек|ЧЕК|№|Номер)[\s#:]*(\d+)', text)
        if check_number:
            data['Номер чека'] = check_number.group(1)
        org_name = re.search(r'^([А-ЯЁA-Z\s]{3,50})', text, re.MULTILINE)
        if org_name:
            data['Организация'] = org_name.group(1).strip()
        return data

    def validate_iin_bin(self, iin_bin):
        if not iin_bin:
            return (False, "ИИН/БИН отсутствует")
        digits = re.sub(r'\D', '', iin_bin)
        if len(digits) != 12:
            return (False, "Должно быть 12 цифр")
        return (True, "OK")

    def validate_check(self, data):
        errors = []
        warnings = []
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
        else:
            try:
                amount_str = data['Сумма'].replace(',', '.').replace(' ', '')
                float(amount_str)
            except ValueError:
                warnings.append("Сумма имеет некорректный формат")
        if 'Дата' not in data:
            errors.append("Дата не найдена")
        if 'Время' not in data:
            warnings.append("Время не найдено")
        return {'is_valid': len(errors) == 0, 'errors': errors, 'warnings': warnings}

    def check_pdf(self, pdf_path):
        result = {'valid': False, 'data': {}, 'qr_data': None, 'errors': [], 'warnings': []}
        if not os.path.exists(pdf_path):
            result['errors'].append("PDF файл не найден")
            return result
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


app = Flask(__name__)
validator = CheckValidator()

@app.route("/", methods=["GET"])
def index():
    return jsonify({
        "message": "PDF Check Validator API",
        "version": "1.0",
        "endpoints": {
            "/": "GET - информация об API",
            "/health": "GET - проверка работоспособности",
            "/upload_pdf": "POST - загрузка PDF для проверки"
        }
    })

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "timestamp": datetime.now().isoformat()})

@app.route("/upload_pdf", methods=["POST"])
def upload_pdf():
    if "file" not in request.files:
        return jsonify({"error": "PDF файл не найден в запросе"}), 400
    file = request.files["file"]
    if file.filename == '':
        return jsonify({"error": "Файл не выбран"}), 400
    if not file.filename.lower().endswith('.pdf'):
        return jsonify({"error": "Файл должен быть в формате PDF"}), 400
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"check_{timestamp}.pdf"
    temp_dir = '/tmp'
    os.makedirs(temp_dir, exist_ok=True)
    filepath = os.path.join(temp_dir, filename)
    try:
        file.save(filepath)
        result = validator.check_pdf(filepath)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": "Ошибка при обработке файла", "details": str(e)}), 500
    finally:
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception as e:
                print(f"Не удалось удалить временный файл: {e}")


if __name__ == "__main__":
    print("=" * 50)
    print("Сервер проверки PDF чеков запущен")
    print("Адрес: http://0.0.0.0:5000")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5000, debug=True)