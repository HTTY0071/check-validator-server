"""
Скрипт для проверки PDF чеков (Казахстан)
Извлекает QR-код и данные чека, валидирует их
"""

import fitz  # PyMuPDF
import re
from PIL import Image
import io
from datetime import datetime

class CheckValidator:
    """Класс для проверки казахстанских чеков"""
    
    def __init__(self):
        # ЭТАЛОННЫЕ ДАННЫЕ ДЛЯ ПРОВЕРКИ
        self.expected_iin = '930326302200'
        self.expected_names = ['НАУРЫЗБАЙ', 'Чикенго', 'ЧИКЕНГО', 'Chickengo']
        
        # Обязательные поля для проверки
        self.required_fields = {
            'ИИН/БИН': r'(?:ИИН/БИН|БИН|ИИН)[\s:]*(\d{12})',
            'РНМ': r'(?:РНМ|Регистрационный номер)[\s:]*(\d+)',
            'Сумма': r'(?:Итого|ИТОГО|Сумма|ВСЕГО|Итого к оплате)[\s:]*(\d+[\s,.]?\d*)',
            'Дата': r'(\d{2}[./-]\d{2}[./-]\d{4}|\d{4}[./-]\d{2}[./-]\d{2})',
            'Время': r'(\d{2}:\d{2}(?::\d{2})?)',
        }
    
    def extract_qr_from_pdf(self, pdf_path):
        """Извлекает QR-код из PDF файла"""
        try:
            print("🔍 Поиск QR-кода в PDF...")
            doc = fitz.open(pdf_path)
            
            for page_num in range(len(doc)):
                page = doc[page_num]
                image_list = page.get_images()
                
                for img in image_list:
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    
                    # Открываем изображение
                    image = Image.open(io.BytesIO(image_bytes))
                    
                    # Декодируем QR-код
                    decoded_objects = pyzbar.decode(image)
                    
                    for obj in decoded_objects:
                        if obj.type == 'QRCODE':
                            qr_data = obj.data.decode('utf-8')
                            print(f"✅ QR-код найден!")
                            doc.close()
                            return qr_data
            
            doc.close()
            print("⚠️  QR-код не найден")
            return None
            
        except Exception as e:
            print(f"❌ Ошибка при извлечении QR-кода: {e}")
            return None
    
    def extract_text_from_pdf(self, pdf_path):
        """Извлекает текст из PDF файла"""
        try:
            print("📄 Извлечение текста из PDF...")
            doc = fitz.open(pdf_path)
            text = ""
            
            for page in doc:
                text += page.get_text()
            
            doc.close()
            
            if text.strip():
                print("✅ Текст успешно извлечен")
                return text
            else:
                print("⚠️  Текст не найден в PDF")
                return None
                
        except Exception as e:
            print(f"❌ Ошибка при извлечении текста: {e}")
            return None
    
    def parse_qr_data(self, qr_string):
        """Парсит данные из QR-кода"""
        data = {}
        
        # Если это URL
        if qr_string.startswith('http'):
            data['qr_url'] = qr_string
            return data
        
        # Парсим параметры (формат: key=value&key2=value2)
        if '&' in qr_string or '=' in qr_string:
            pairs = qr_string.split('&')
            for pair in pairs:
                if '=' in pair:
                    key, value = pair.split('=', 1)
                    data[key] = value
        
        return data
    
    def parse_check_text(self, text):
        """Извлекает данные чека из текста"""
        data = {}
        
        print("\n🔎 Поиск данных в тексте...")
        
        for field_name, pattern in self.required_fields.items():
            match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
            if match:
                value = match.group(1).strip()
                data[field_name] = value
                print(f"  ✓ {field_name}: {value}")
            else:
                print(f"  ✗ {field_name}: не найден")
        
        # Поиск номера чека
        check_number = re.search(r'(?:Чек|ЧЕК|№|Номер)[\s#:]*(\d+)', text)
        if check_number:
            data['Номер чека'] = check_number.group(1)
            print(f"  ✓ Номер чека: {data['Номер чека']}")
        
        # Поиск названия организации
        org_name = re.search(r'^([А-ЯЁ\s]{3,50})', text, re.MULTILINE)
        if org_name:
            data['Организация'] = org_name.group(1).strip()
            print(f"  ✓ Организация: {data['Организация']}")
        
        return data
    
    def validate_iin_bin(self, iin_bin):
        """Проверяет корректность ИИН/БИН"""
        # Удаляем все нецифровые символы
        digits = re.sub(r'\D', '', iin_bin)
        
        if len(digits) != 12:
            return False, "Должно быть 12 цифр"
        
        return True, "OK"
    
    def validate_check(self, data):
        """Валидирует данные чека"""
        errors = []
        warnings = []
        
        print("\n🔍 Валидация данных чека...")
        
        # Проверка ИИН/БИН
        if 'ИИН/БИН' in data:
            is_valid, message = self.validate_iin_bin(data['ИИН/БИН'])
            if not is_valid:
                errors.append(f"ИИН/БИН некорректен: {message}")
                print(f"  ✗ ИИН/БИН: {message}")
            else:
                print(f"  ✓ ИИН/БИН: валиден")
        else:
            errors.append("ИИН/БИН продавца не найден")
            print(f"  ✗ ИИН/БИН: не найден")
        
        # Проверка РНМ
        if 'РНМ' not in data:
            errors.append("РНМ (регистрационный номер кассы) не найден")
            print(f"  ✗ РНМ: не найден")
        else:
            print(f"  ✓ РНМ: найден")
        
        # Проверка суммы
        if 'Сумма' not in data:
            errors.append("Сумма чека не найдена")
            print(f"  ✗ Сумма: не найдена")
        else:
            print(f"  ✓ Сумма: найдена")
        
        # Проверка даты
        if 'Дата' not in data:
            errors.append("Дата чека не найдена")
            print(f"  ✗ Дата: не найдена")
        else:
            print(f"  ✓ Дата: найдена")
        
        is_valid = len(errors) == 0
        
        return {
            'is_valid': is_valid,
            'errors': errors,
            'warnings': warnings
        }
    
    def check_pdf(self, pdf_path):
        """Главная функция проверки PDF чека"""
        print("=" * 60)
        print(f"🔍 ПРОВЕРКА ЧЕКА: {pdf_path}")
        print("=" * 60)
        
        result = {
            'valid': False,
            'data': {},
            'qr_data': None,
            'errors': [],
            'warnings': []
        }
        
        # Шаг 1: Извлечение QR-кода
        qr_data = self.extract_qr_from_pdf(pdf_path)
        if qr_data:
            result['qr_data'] = qr_data
            parsed_qr = self.parse_qr_data(qr_data)
            result['data'].update(parsed_qr)
            
            if 'qr_url' in parsed_qr:
                result['warnings'].append(f"QR-код содержит ссылку: {parsed_qr['qr_url']}")
        else:
            result['warnings'].append("QR-код не найден в PDF")
        
        # Шаг 2: Извлечение текста
        text = self.extract_text_from_pdf(pdf_path)
        if not text:
            result['errors'].append("Не удалось извлечь текст из PDF")
            return result
        
        # Шаг 3: Парсинг данных
        parsed_data = self.parse_check_text(text)
        result['data'].update(parsed_data)
        
        # Шаг 4: Валидация
        validation = self.validate_check(result['data'])
        result['valid'] = validation['is_valid']
        result['errors'].extend(validation['errors'])
        result['warnings'].extend(validation['warnings'])
        
        return result
    
    def print_result(self, result):
        """Красиво выводит результат проверки"""
        print("\n" + "=" * 60)
        print("📊 РЕЗУЛЬТАТ ПРОВЕРКИ")
        print("=" * 60)
        
        if result['valid']:
            print("✅ ЧЕК ВАЛИДЕН\n")
        else:
            print("❌ ЧЕК НЕ ПРОШЁЛ ПРОВЕРКУ\n")
        
        # Данные чека
        if result['data']:
            print("📋 Данные чека:")
            for key, value in result['data'].items():
                if key != 'qr_url':
                    print(f"  • {key}: {value}")
        
        # QR-код
        if result['qr_data']:
            print(f"\n🔲 QR-код найден")
            if 'qr_url' in result['data']:
                print(f"  Ссылка: {result['data']['qr_url']}")
        
        # Ошибки
        if result['errors']:
            print(f"\n❌ Ошибки ({len(result['errors'])}):")
            for error in result['errors']:
                print(f"  • {error}")
        
        # Предупреждения
        if result['warnings']:
            print(f"\n⚠️  Предупреждения ({len(result['warnings'])}):")
            for warning in result['warnings']:
                print(f"  • {warning}")
        
        print("=" * 60)


# ===== ИСПОЛЬЗОВАНИЕ =====

if __name__ == '__main__':
    # Создаём валидатор
    validator = CheckValidator()
    
    # Путь к PDF файлу
    pdf_file = '/Users/ela/Documents/receipt.pdf'  # Замените на путь к вашему файлу
    
    # Проверяем чек
    result = validator.check_pdf(pdf_file)
    
    # Выводим результат
    validator.print_result(result)
    
    # Можно получить результат как словарь для дальнейшей обработки
    print("\n📦 Результат в формате dict:")
    print(result)