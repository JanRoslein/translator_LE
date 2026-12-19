# Setup & Deployment Checklist

Use this checklist to ensure everything is properly configured.

## Initial Setup

### Prerequisites
- [ ] Python 3.9+ installed
- [ ] pip installed and up to date
- [ ] Git installed (optional, for version control)
- [ ] Code editor or IDE installed

### Project Setup
- [ ] Project downloaded/cloned
- [ ] Navigated to `translation_app` directory
- [ ] Virtual environment created (`python -m venv venv`)
- [ ] Virtual environment activated
- [ ] Dependencies installed (`pip install -r requirements.txt`)

### Configuration
- [ ] `.env` file created from `.env.example`
- [ ] `LLM_BASE_URL` configured (e.g., `http://localhost:8080/v1`)
- [ ] `LLM_MODEL` set to your model name
- [ ] `SECRET_KEY` set to a secure random value
- [ ] `FLASK_ENV` set to `development` or `production`
- [ ] `FLASK_DEBUG` configured appropriately

### LLM Server
- [ ] llama.cpp server downloaded
- [ ] Model file downloaded (e.g., Qwen3.5-35B GGUF file)
- [ ] llama.cpp server started and running
- [ ] Server accessible at configured `LLM_BASE_URL`
- [ ] Tested with `curl http://localhost:8080/v1/models`

### Running the Application
- [ ] Application started (`python run.py`)
- [ ] Server running at configured host:port
- [ ] No errors in console output
- [ ] Can access application in browser

## Testing

### Basic Tests
- [ ] Can open main page (`/`)
- [ ] Form displays correctly
- [ ] Can enter text in textarea
- [ ] File upload area visible

### Functionality Tests
- [ ] Can paste text and translate
- [ ] Can upload PDF file and translate
- [ ] Can upload DOCX file and translate
- [ ] Language selection works
- [ ] Translation completes successfully
- [ ] Result displays correctly

### Error Handling Tests
- [ ] Empty form shows validation error
- [ ] Invalid file type shows error
- [ ] Large file shows error
- [ ] LLM server down shows appropriate error
- [ ] Network issues handled gracefully

### UI Tests
- [ ] Loading spinner shows during translation
- [ ] Copy to clipboard works
- [ ] Download translation works
- [ ] Responsive design works on mobile
- [ ] Tab switching (text/file) works

### API Tests
- [ ] `GET /api/languages` returns languages
- [ ] `GET /health` returns healthy status
- [ ] `POST /translate` returns JSON response

### Unit Tests
```bash
python -m pytest tests/ -v
```
- [ ] All tests pass
- [ ] No critical errors
- [ ] Service layer tests pass
- [ ] Route tests pass

## Performance Checks

### Speed
- [ ] Small text (<1000 chars) translates in <5 seconds
- [ ] Medium text (<10000 chars) translates in <15 seconds
- [ ] Large text translates with visible progress

### Resource Usage
- [ ] Memory usage reasonable (<500MB for typical use)
- [ ] CPU usage normal during translation
- [ ] No memory leaks on repeated translations

### Caching
- [ ] Identical translations use cache
- [ ] Cache statistics available
- [ ] Cache doesn't grow unbounded

## Security Checks

### File Uploads
- [ ] Only PDF and DOCX files accepted
- [ ] File size limits enforced
- [ ] Corrupted files handled
- [ ] No path traversal possible

### Input Validation
- [ ] Text length limits enforced
- [ ] Malicious input rejected
- [ ] XSS attacks prevented
- [ ] CSRF protection working

### Configuration
- [ ] Secret key not hardcoded
- [ ] Debug mode off in production
- [ ] Sensitive data not logged
- [ ] Environment variables used for config

## Production Readiness

### Deployment
- [ ] Application tested in production environment
- [ ] Gunicorn or similar WSGI server configured
- [ ] Reverse proxy (nginx/Apache) configured
- [ ] SSL/TLS certificates installed
- [ ] Static files served correctly

### Monitoring
- [ ] Logging configured
- [ ] Log rotation set up
- [ ] Health check endpoint working
- [ ] Error tracking in place

### Backup
- [ ] Environment variables backed up
- [ ] Configuration files versioned
- [ ] Database backup strategy (if using)

### Documentation
- [ ] README.md reviewed
- [ ] Installation steps documented
- [ ] Troubleshooting guide available
- [ ] API documentation complete

## Browser Compatibility

- [ ] Chrome/Chromium works
- [ ] Firefox works
- [ ] Safari works
- [ ] Edge works
- [ ] Mobile browsers work

## Accessibility

- [ ] Keyboard navigation works
- [ ] Screen reader compatible
- [ ] Color contrast adequate
- [ ] Form labels present
- [ ] Error messages clear

## Performance Optimization

### Frontend
- [ ] CSS minified (optional)
- [ ] JS minified (optional)
- [ ] Images optimized (if any)
- [ ] No unnecessary requests

### Backend
- [ ] Database connections pooled (if using)
- [ ] Caching enabled
- [ ] Static files cached
- [ ] Gzip compression enabled

## Final Verification

### Complete Workflow Test
1. [ ] Navigate to home page
2. [ ] Enter test text
3. [ ] Select source language (English)
4. [ ] Select target language (Spanish)
5. [ ] Click Translate
6. [ ] Verify translation appears
7. [ ] Test copy to clipboard
8. [ ] Test download
9. [ ] Verify statistics display

### Edge Cases
- [ ] Very long text (>100k chars)
- [ ] Empty file upload
- [ ] Corrupted PDF
- [ ] Special characters in text
- [ ] Mixed language text
- [ ] Unicode characters
- [ ] Right-to-left text (Arabic, Hebrew)

### Documentation Review
- [ ] QUICK_START.md accurate
- [ ] INSTALLATION.md complete
- [ ] PROJECT_SUMMARY.md up to date
- [ ] README.md includes all info

## Maintenance

### Regular Tasks
- [ ] Dependencies updated monthly
- [ ] Security patches applied
- [ ] Logs reviewed periodically
- [ ] Performance monitored
- [ ] Backups performed

### Updates
- [ ] Update procedure documented
- [ ] Rollback plan in place
- [ ] Testing environment available
- [ ] Changelog maintained

## Success Criteria

### Basic Functionality ✓
- Application runs without errors
- Can translate text successfully
- File upload works
- All languages available

### User Experience ✓
- Clean, modern interface
- Fast response times
- Clear error messages
- Intuitive workflow

### Reliability ✓
- No crashes during normal use
- Handles errors gracefully
- Consistent results
- Cache working properly

### Security ✓
- No security vulnerabilities
- Input validation working
- File upload secure
- No data leaks

---

## Quick Reference Commands

```bash
# Setup
./setup.sh

# Run application
python run.py

# Run tests
python -m pytest tests/ -v

# Production (Gunicorn)
gunicorn -w 4 -b 0.0.0.0:5000 run:app

# View logs
tail -f logs/app.log

# Health check
curl http://localhost:5000/health

# Get languages
curl http://localhost:5000/api/languages
```

---

**Status**: Ready for production when all items checked ✓

**Last Updated**: 2024  
**Version**: 1.0.0