# Translation Pro - User Manual

## Table of Contents
1. [Introduction](#introduction)
2. [Getting Started](#getting-started)
3. [Text Translation](#text-translation)
4. [DOCX Translation](#docx-translation)
5. [PDF Translation](#pdf-translation)
6. [Task Management](#task-management)
7. [API Usage](#api-usage)
8. [Troubleshooting](#troubleshooting)
9. [Best Practices](#best-practices)

---

## Introduction

Translation Pro is a modern, async-powered translation service that supports:
- **Text Translation**: Translate raw text between 10 languages
- **DOCX Translation**: Upload and translate Word documents
- **PDF Translation**: Extract and translate text from PDF files
- **Async Processing**: Background task processing with real-time status updates
- **Secure Storage**: UUID-based secure file storage with automatic cleanup

### Features
- ⚡ Fast async processing with Celery workers
- 🔒 Secure file handling with automatic cleanup
- 📱 Fully responsive web interface
- 🌐 Support for 10 languages
- 📊 Real-time task status monitoring
- 🔄 Automatic retry and error handling

### Supported Languages
- English (en)
- Spanish (es)
- French (fr)
- German (de)
- Italian (it)
- Portuguese (pt)
- Russian (ru)
- Chinese (zh)
- Japanese (ja)
- Korean (ko)

---

## Getting Started

### Installation

1. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Install Redis**
   ```bash
   # Docker (recommended)
   docker run -d -p 6379:6379 --name translation-redis redis:trixie
   
   # or via docker compose (defined in docker-compose.yml)
   docker compose up -d redis
   ```

3. **Start the Application**
   ```bash
   # Terminal 1: Start Flask app
   python run.py
   
   # Terminal 2: Start Celery worker (needed for async file translation)
   python run.py --worker
   ```

4. **Access the Application**
   Open your browser and navigate to:
   ```
   http://localhost:5000
   ```

---

## Text Translation

### Web Interface

1. **Navigate to Text Translation**
   - Open the application
   - Select "Text" tab (default)

2. **Enter Your Text**
   - Type or paste your text in the textarea
   - Maximum 5,000 characters

3. **Select Languages**
   - Choose source language (default: English)
   - Choose target language (default: Spanish)
   - Click the swap icon (🔄) to exchange languages

4. **Translate**
   - Click the "Translate" button
   - Wait for processing (5-10 seconds)

5. **View Results**
   - Translation appears in the output panel
   - Copy to clipboard or download as file

### API Usage

```bash
# Submit translation
curl -X POST http://localhost:5000/api/translate/text \
  -H "Content-Type: application/json" \
  -d '{
    "source_text": "Hello, world!",
    "source_lang": "en",
    "target_lang": "es"
  }'

# Response
{
  "success": true,
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "message": "Text translation submitted",
  "estimated_time": "5-10 seconds"
}
```

### Check Status
```bash
curl http://localhost:5000/api/task/550e8400-e29b-41d4-a716-446655440000/status
```

### Download Result
```bash
curl -O http://localhost:5000/api/task/550e8400-e29b-41d4-a716-446655440000/download
```

---

## DOCX Translation

### Web Interface

1. **Navigate to File Upload**
   - Open the application
   - Click the "File" tab

2. **Upload Document**
   - Drag and drop your DOCX file, or
   - Click to browse and select a file
   - Supported format: .docx only
   - Maximum size: 100 MB

3. **Select Languages**
   - Choose source language
   - Choose target language
   - Languages are automatically detected from document content if possible

4. **Translate**
   - Click the "Translate" button
   - Wait for processing (15-30 seconds)

5. **View & Download**
   - Translation appears in the output panel
   - Download as text file

### API Usage

```bash
# Upload DOCX file
curl -X POST http://localhost:5000/api/translate/docx \
  -F "source_file=@document.docx" \
  -F "source_lang=en" \
  -F "target_lang=fr"

# Response
{
  "success": true,
  "task_id": "660e8400-e29b-41d4-a716-446655440001",
  "filename": "document.docx",
  "status": "pending",
  "message": "DOCX translation submitted",
  "estimated_time": "15-30 seconds"
}
```

### Notes
- Text is extracted from DOCX paragraphs and tables
- Formatting is not preserved in translation
- Results are provided as plain text files

---

## PDF Translation

### Web Interface

1. **Navigate to File Upload**
   - Open the application
   - Click the "File" tab

2. **Upload PDF**
   - Drag and drop your PDF file, or
   - Click to browse and select a file
   - Supported format: .pdf only
   - Maximum size: 100 MB

3. **Select Languages**
   - Choose source language
   - Choose target language

4. **Translate**
   - Click the "Translate" button
   - Wait for processing (20-40 seconds)

5. **View & Download**
   - Translation appears in the output panel
   - Download as text file

### API Usage

```bash
# Upload PDF file
curl -X POST http://localhost:5000/api/translate/pdf \
  -F "source_file=@document.pdf" \
  -F "source_lang=en" \
  -F "target_lang=de"

# Response
{
  "success": true,
  "task_id": "770e8400-e29b-41d4-a716-446655440002",
  "filename": "document.pdf",
  "status": "pending",
  "message": "PDF translation submitted",
  "estimated_time": "20-40 seconds"
}
```

### Notes
- PDF text extraction depends on PDF format
- Scanned images in PDFs are not supported (requires OCR)
- Results are provided as plain text files

---

## Task Management

### Check Task Status

**Web Interface**:
- Task ID is displayed when submitted
- Status updates automatically
- Progress bar shows completion percentage

**API**:
```bash
# Check status
curl http://localhost:5000/api/task/<TASK_ID>/status

# Response
{
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "completed",
  "successful": true,
  "translation": "Translation content here...",
  "source_lang": "en",
  "target_lang": "es",
  "output_path": "/path/to/translation.txt",
  "timestamp": "2026-04-01T12:00:00"
}
```

### Download Translation

**Web Interface**:
- Click "Download" button in output panel
- File is automatically saved

**API**:
```bash
curl -O http://localhost:5000/api/task/<TASK_ID>/download
```

### Task Status States

| Status | Description |
|--------|-------------|
| **pending** | Task is waiting in queue |
| **processing** | Task is being processed |
| **completed** | Translation completed successfully |
| **failed** | Translation failed (check error message) |

### System Statistics

Check queue lengths and worker status:
```bash
curl http://localhost:5000/api/stats
```

---

## API Usage

### Base URL
```
http://localhost:5000
```

### Available Endpoints

#### Text Translation
```
POST /api/translate/text
```

#### DOCX Translation
```
POST /api/translate/docx
```

#### PDF Translation
```
POST /api/translate/pdf
```

#### Check Status
```
GET /api/task/<task_id>/status
```

#### Download Result
```
GET /api/task/<task_id>/download
```

#### Get Languages
```
GET /api/languages
```

#### Health Check
```
GET /api/health
```

#### System Stats
```
GET /api/stats
```

### Error Handling

```bash
# Example error response
{
  "success": false,
  "error": "File too large (max 10MB)"
}
```

### Common Error Codes

| Code | Description |
|------|-------------|
| 400 | Bad request, invalid input |
| 401 | Unauthorized |
| 403 | Forbidden |
| 404 | Not found |
| 413 | File too large |
| 429 | Too many requests |
| 500 | Internal server error |

---

## Troubleshooting

### Task Stuck in "pending" State

**Possible Causes**:
- No Celery workers running
- Queue is full
- Worker crashed

**Solutions**:
```bash
# Check if workers are running
celery -A celery_config.celery_app inspect ping

# Start worker if needed
python run.py --worker

# Check queue length
redis-cli LLEN text_translations
```

### Translation Failed

**Possible Causes**:
- Invalid language codes
- File format issues
- Text too long
- Service error

**Solutions**:
1. Check language codes are valid (2-letter ISO codes)
2. Verify file format is correct
3. Check text length limits
4. Review error message in response

### File Upload Issues

**Possible Causes**:
- File too large (> 10MB)
- Unsupported format
- Corrupted file

**Solutions**:
1. Compress file if too large
2. Convert to supported format (.docx or .pdf)
3. Try re-saving file

### Redis Connection Error

**Possible Causes**:
- Redis not running
- Wrong Redis configuration
- Network issues

**Solutions**:
```bash
# Check Redis status
redis-cli ping

# Start Redis if not running
redis-server --daemonize yes

# Check configuration
cat .env | grep REDIS
```

### Workers Not Processing Tasks

**Possible Causes**:
- Workers crashed
- Task routing issues
- Queue configuration problems

**Solutions**:
```bash
# Restart workers
pkill -f "celery -A celery_config.celery_app"
python run.py --worker &

# Check worker logs
tail -f logs/app.log

# Test worker connectivity
celery -A celery_config.celery_app inspect ping
```

---

## Best Practices

### For Text Translation

1. **Keep Text Short**: Limit to 5,000 characters for faster processing
2. **Validate Language Codes**: Use correct 2-letter ISO codes
3. **Check Status**: Poll status before downloading
4. **Download Promptly**: Task directories are cleaned up automatically

### For File Translation

1. **Optimize Files**: Compress large files before upload
2. **Use Supported Formats**: Only .docx and .pdf
3. **Extract Text First**: For complex PDFs, consider text extraction
4. **Review Results**: Translation is in plain text, not original format

### For API Usage

1. **Implement Retry Logic**: Handle transient errors gracefully
2. **Monitor Queue**: Check stats before submitting large batches
3. **Use Task IDs**: Store task IDs for status tracking
4. **Respect Rate Limits**: 100 requests/hour for text, 50 for files

### Security

1. **Never Commit Secrets**: Use environment variables
2. **Enable HTTPS**: In production
3. **Monitor Logs**: Review security logs regularly
4. **Clean Up**: Task directories are auto-deleted

---

## Performance Tips

### Optimization

1. **Use Workers**: Run multiple Celery workers for parallel processing
2. **Monitor Queues**: Keep queue lengths reasonable
3. **Batch Processing**: Submit multiple tasks in parallel
4. **Caching**: Cache frequently used translations

### Scaling

1. **Horizontal**: Add more workers on different servers
2. **Vertical**: Increase worker concurrency
3. **Redis**: Use Redis Sentinel for high availability
4. **Load Balancing**: Distribute requests across multiple Flask instances

---

## Getting Help

### Documentation
- [API Documentation](./api_endpoints.md)
- [Quick Start Guide](../QUICK_START.md)
- [Security Guide](../SECURITY_README.md)

### Logs
- Application logs: `logs/app.log`
- Worker logs: stdout/stderr of the `python run.py --worker` process

### Support
- Check GitHub issues for common problems
- Review error messages carefully
- Contact support with task IDs and error details

---

**Last Updated**: April 2026  
**Version**: 2.0.0

For additional information, please refer to the complete documentation suite.