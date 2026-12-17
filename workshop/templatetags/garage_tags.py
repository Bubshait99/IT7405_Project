from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    # Keeps search/filter parameters when paginating: href="?{% url_replace page=3 %}"
    query = context['request'].GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    return query.urlencode()


@register.filter
def bhd(value):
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
