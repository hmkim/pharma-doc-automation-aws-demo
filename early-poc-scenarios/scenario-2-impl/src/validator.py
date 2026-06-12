"""
XSD 스키마 기반 XML 검증 모듈
"""

import xmlschema


def validate_xml(xml_content: str, xsd_path: str) -> dict:
    """XML 문자열을 XSD 스키마에 대해 검증"""
    schema = xmlschema.XMLSchema(xsd_path)
    is_valid = schema.is_valid(xml_content)
    errors = []
    if not is_valid:
        for error in schema.iter_errors(xml_content):
            errors.append({
                "path": str(error.path) if error.path else "",
                "message": str(error.reason) if error.reason else str(error),
            })
    return {
        "is_valid": is_valid,
        "errors": errors,
        "error_count": len(errors),
    }
