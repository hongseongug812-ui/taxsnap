# 🧾 TaxSnap - AI 기반 영수증 세무 자동화 솔루션

> OpenCV와 Tesseract OCR을 활용해 영수증을 스캔하고, 간편장부(엑셀)를 자동 생성하는 웹 서비스

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-4.8+-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)
![AWS](https://img.shields.io/badge/AWS_EC2-Ubuntu-FF9900?style=for-the-badge&logo=amazonec2&logoColor=white)
![Tesseract](https://img.shields.io/badge/Tesseract-OCR-4285F4?style=for-the-badge&logo=google&logoColor=white)

---

## 📌 프로젝트 소개

**TaxSnap**은 소상공인과 프리랜서를 위한 세무 자동화 도구입니다.

스마트폰으로 영수증을 촬영하면 AI가 자동으로:
- 📷 이미지 왜곡 보정 (Perspective Transform)
- 🔍 텍스트 추출 (OCR)
- 📊 간편장부 엑셀 생성
- 💰 예상 세금 계산 (VAT + 종합소득세)

---

## 🔧 기술적 챌린지

### 1. OpenCV - 문서 왜곡 보정
```
원본 이미지 → Edge Detection → Contour 검출 → Perspective Transform → 정면 뷰
```
- **Canny Edge Detection**: 동적 임계값으로 외곽선 검출
- **Contour Filtering**: 면적 10% 미만 노이즈 제거
- **Homography Matrix**: 4점 좌표 기반 투영 변환
- **안전장치**: 보정 실패 시 원본 이미지 fallback

### 2. Tesseract OCR + Regex 파싱
```
이미지 → Grayscale → AutoContrast → OCR → Regex Parsing
```
- **이미지 전처리**: 이진화 없이 AutoContrast만 적용 (글자 손실 방지)
- **PSM 6 모드**: 단일 텍스트 블록 가정 (영수증에 최적)
- **스마트 파싱**:
  - 브랜드 키워드 우선 검색 (CU, 스타벅스 등)
  - 키워드 라인의 마지막 숫자 = 금액
  - 노이즈 라인 자동 필터링

### 3. AWS EC2 배포
```
Client → Nginx (Reverse Proxy) → Uvicorn → FastAPI
```
- Ubuntu 22.04 LTS
- Tesseract OCR + 한글 언어팩
- Nginx + Let's Encrypt SSL

---

## 🛠️ 기술 스택

| 분류 | 기술 |
|------|------|
| **Backend** | Python 3.9+, FastAPI, Uvicorn |
| **OCR Engine** | Tesseract OCR, Pytesseract |
| **Image Processing** | OpenCV, Pillow, NumPy |
| **Excel Generation** | openpyxl |
| **Frontend** | HTML5, CSS3, JavaScript, Bootstrap 5 |
| **Infra** | AWS EC2, Ubuntu, Nginx |

---

## 📁 프로젝트 구조

```
TaxSnap/
├── main.py              # FastAPI 메인 서버 (라우팅, API)
├── ocr_service.py       # Tesseract OCR 연동 & 정규표현식 파싱
├── preprocessing.py     # OpenCV 이미지 전처리 (투영 변환)
├── tax_calculator.py    # 세금 계산 로직 & 엑셀 생성
├── requirements.txt     # Python 의존성
├── templates/
│   └── index.html       # 프론트엔드 UI
├── uploads/             # 업로드된 영수증 (임시)
└── downloads/           # 생성된 엑셀 파일
```

---

## 🚀 실행 방법

### 1. Tesseract OCR 설치

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install tesseract-ocr tesseract-ocr-kor -y
```

**macOS:**
```bash
brew install tesseract tesseract-lang
```

**Windows:**
1. [Tesseract Installer](https://github.com/UB-Mannheim/tesseract/wiki) 다운로드
2. 설치 시 "Additional language data" → Korean 체크
3. 설치 경로를 PATH 환경변수에 추가

### 2. Python 패키지 설치

```bash
pip install -r requirements.txt
```

### 3. 서버 실행

```bash
python main.py
```

브라우저에서 `http://localhost:8000` 접속

---

## 📊 세금 계산 로직

### 부가가치세 (VAT)
```python
VAT = (매출 × 10%) - (매입 × 10%)
```

### 종합소득세 (2024년 기준 누진세율)

| 과세표준 | 세율 | 누진공제 |
|---------|------|---------|
| 1,400만원 이하 | 6% | - |
| 5,000만원 이하 | 15% | 126만원 |
| 8,800만원 이하 | 24% | 576만원 |
| 8,800만원 초과 | 35% | 1,490만원 |

---

## 📝 API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | 메인 페이지 렌더링 |
| `POST` | `/calculate` | 세금 계산 또는 영수증 OCR |
| `GET` | `/download/{filename}` | 엑셀 파일 다운로드 |
| `GET` | `/health` | 서버 상태 확인 |

---

## 📄 License

MIT License

---

## 👤 Author

**TaxSnap Team**

⭐ 이 프로젝트가 도움이 되었다면 Star를 눌러주세요!
