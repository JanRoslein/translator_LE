"""
Flask-WTF Forms for the Translation Application.

Provides form validation for user inputs including text area,
file uploads, and language selection.
"""

from flask_wtf import FlaskForm
from wtforms import TextAreaField, SelectField, FileField, SubmitField
from wtforms.validators import DataRequired, Optional, Length, ValidationError
from pathlib import Path

from config import Config


# Language options (code, display name) from the single config source
LANGUAGES = [('auto', 'Detekovat jazyk')] + [
    (code, name) for code, name in Config.SUPPORTED_LANGUAGES.items()
]


class TranslationForm(FlaskForm):
    """
    Main translation form with support for:
    - Text input (textarea)
    - File upload (PDF/DOCX)
    - Language selection
    """
    
    # Text input field
    text_input = TextAreaField(
        'Text k překladu',
        validators=[
            Optional(),
            Length(
                max=500000,
                message='Text nesmí přesáhnout 500 000 znaků'
            )
        ],
        render_kw={'placeholder': 'Sem vložte svůj text...'}
    )

    # File upload field
    file_input = FileField(
        'Nahrát soubor',
        validators=[Optional()]
    )

    # Input language selection
    source_language = SelectField(
        'Zdrojový jazyk',
        choices=LANGUAGES,
        validators=[DataRequired(message='Vyberte prosím zdrojový jazyk')],
        render_kw={'class': 'form-select'}
    )

    # Output language selection
    target_language = SelectField(
        'Cílový jazyk',
        choices=LANGUAGES,
        validators=[DataRequired(message='Vyberte prosím cílový jazyk')],
        render_kw={'class': 'form-select'}
    )

    # Submit button
    submit = SubmitField(
        'Přeložit',
        render_kw={'class': 'btn-primary'}
    )
    
    def validate(self, extra_validators=None):
        """
        Custom validation to ensure at least one input source is provided.
        
        Args:
            extra_validators: Additional validators (from WTForms)
        
        Returns:
            bool: True if validation passes, False otherwise
        """
        if not super().validate(extra_validators):
            return False
        
        # Check if at least one input source is provided
        if not self.text_input.data and not self.file_input.data:
            self.text_input.errors.append(
                'Zadejte prosím text k překladu (vložte text nebo nahrajte soubor)'
            )
            return False
        
        # Validate file if provided
        if self.file_input.data:
            if not self.validate_file():
                return False
        
        return True
    
    def validate_file(self):
        """
        Validate uploaded file type and size.
        
        Returns:
            bool: True if file is valid, False otherwise
        """
        from config import Config
        
        file = self.file_input.data
        
        # Check file extension
        if file and file.filename:
            filename = file.filename
            ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
            
            if ext not in Config.ALLOWED_EXTENSIONS:
                self.file_input.errors.append(
                    f'Povolené jsou pouze soubory PDF a DOCX (aktuální: {ext.upper()})'
                )
                return False
            
            # Check file size
            file.seek(0, 2)  # Seek to end
            file_size = file.tell()
            file.seek(0)  # Reset to beginning
            
            max_size = Config.MAX_FILE_SIZE_MB * 1024 * 1024
            if file_size > max_size:
                self.file_input.errors.append(
                    f'Soubor překračuje limit {Config.MAX_FILE_SIZE_MB} MB'
                )
                return False
        
        return True
    
    def get_text_data(self):
        """
        Get text data from either textarea or file upload.
        
        Returns:
            tuple: (text_content, source_type) where source_type is 'text' or 'file'
        """
        if self.text_input.data:
            return self.text_input.data, 'text'
        elif self.file_input.data:
            return self.file_input.data, 'file'
        return None, None