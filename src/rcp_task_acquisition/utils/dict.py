import dataclasses


def dataclass_to_dict(obj):
    dct = {}
    for field in dataclasses.fields(obj):
        value = getattr(obj, field.name)
        if dataclasses.is_dataclass(value) and isinstance(value, object):
            value = dataclass_to_dict(value)
        dct[field.name] = value
    return dct
