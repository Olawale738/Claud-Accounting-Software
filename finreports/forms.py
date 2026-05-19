"""Aetheryon — Minimal forms (most views use direct POST processing)."""
from django import forms

class DateRangeForm(forms.Form):
    start_date = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}), required=False)
    end_date   = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}), required=False)
