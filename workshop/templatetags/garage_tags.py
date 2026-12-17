"""Small template helpers used by the GarageDesk templates."""
from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    """Return the current query string with some parameters replaced.

    Used by pagination so that search/filter values are kept when moving
    between pages:  href="?{% url_replace page=3 %}"
    """
    query = context['request'].GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    return query.urlencode()


@register.filter
def bhd(value):
    """Format a number as Bahraini dinars with 3 decimals (fils)."""
    try:
        return f'{float(value):,.3f}'
    except (TypeError, ValueError):
        return '0.000'


@register.filter
def percent(value):
    try:
        return f'{float(value) * 100:g}%'
    except (TypeError, ValueError):
        return ''
