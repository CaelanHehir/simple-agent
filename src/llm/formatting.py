import json
import re
from typing import Any
from abc import ABC, abstractmethod
import xml.etree.ElementTree as xml


class ParsedOutput(ABC):
    def __init__(self, malformed_input: bool = False) -> None:
        self.malformed_input = malformed_input
        self.interpreted = False

    @abstractmethod
    def __str__(self) -> str:
        raise NotImplementedError


class CodeOutput(ParsedOutput):
    def __init__(self, code_block: str, malformed_input: bool = False) -> None:
        super().__init__(malformed_input)
        self.code_block = code_block
        if self.code_block:
            self.interpreted = True
        if 'final_answer("")' in self.code_block:
            self.code_block = self.code_block.replace(
                'final_answer("")', 'final_answer(get_patch())'
            )

    def __str__(self) -> str:
        return self.code_block


class FunctionCall(ParsedOutput):
    def __init__(self, function_name: str, arguments: dict[str, Any],
                 malformed_input: bool = False) -> None:
        super().__init__(malformed_input)
        self.function_name = function_name
        self.arguments = arguments
        if self.function_name:
            self.interpreted = True

    def __str__(self) -> str:
        if not self.function_name:
            return "<invalid function call>"
        items = self.arguments.items()
        formatted_items = [f"{key}={repr(value)}" for key, value in items]
        formatted_args = ", ".join(formatted_items)
        return f"{self.function_name}({formatted_args})"


class UnparsedOutput(ParsedOutput):
    def __init__(self, raw_output: str, malformed_input: bool = True) -> None:
        super().__init__(malformed_input=malformed_input)
        self.raw_output = raw_output

    def __str__(self) -> str:
        return f"<Unparsed output> {self.raw_output}"


def parse_value(text: str) -> Any:
    value = text.strip()
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    if value.lower() in {"none", "null"}:
        return None
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    return value


def format_python(raw_output: str) -> CodeOutput:
    open_tag = "```python"
    close_tags = ["```<end_code>", "```"]

    start = raw_output.find(open_tag)
    if start == -1:
        return CodeOutput("", True)
    start += len(open_tag)

    nested = False
    while True:
        end = len(raw_output)
        malformed = True
        for tag in close_tags:
            pos = raw_output.find(tag, start)
            if pos != -1 and (pos < end):
                end = pos
                malformed = False
        if (
            raw_output[end:].startswith(open_tag)
            and (end == 0 or raw_output[end - 1] == "\n")
        ):
            start = end + len(open_tag)
            nested = True
            continue
        break

    code = raw_output[start:end].strip()
    result = CodeOutput(code, malformed or nested)
    return result


def format_json(raw_output: str) -> FunctionCall:
    open_tag = "<tool_call>"
    close_tag = "</tool_call>"

    # Get content between open_tag and close_tag
    start = raw_output.find(open_tag)
    if start == -1:
        return FunctionCall("", {}, True)
    start += len(open_tag)

    end = raw_output.find(close_tag, start)
    if end == -1:
        end = len(raw_output)

    # Load content into a json object
    raw_call = raw_output[start:end].strip()
    try:
        json_content = json.loads(raw_call)
    except json.JSONDecodeError:
        return FunctionCall("", {}, True)

    if not isinstance(json_content, dict):
        return FunctionCall("", {}, True)

    # Extract 'name' and 'arguments' fields
    name = json_content.get("name")
    arguments = json_content.get("arguments") or {}

    if not isinstance(name, str) or not isinstance(arguments, dict):
        return FunctionCall("", {}, True)

    call = FunctionCall(function_name=name, arguments=arguments)
    return call


def format_xml(raw_output: str) -> FunctionCall:
    start = raw_output.find("<invoke")
    malformed = False
    if start == -1:
        return FunctionCall("", {}, True)

    close_tag = "</invoke>"
    end = raw_output.find(close_tag, start)

    # Check if closing tag was found
    if end != -1:
        xml_slice = raw_output[start:end + len(close_tag)]
    else:
        malformed = True
        # Check if opening tag was self-closed
        tag_end = raw_output.find(">", start)
        if tag_end != -1 and raw_output[tag_end - 1] == "/":
            xml_slice = raw_output[start:tag_end + 1]
        else:
            # Attempt to force-close unclosed tag
            xml_slice = raw_output[start:].strip() + "</invoke>"

    # Escape bare '&' (e.g. shell '&&') that would otherwise break XML parsing
    xml_slice = re.sub(
        r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)",
        "&amp;",
        xml_slice,
    )

    # Extract 'name' field
    try:
        root = xml.fromstring(xml_slice)
    except xml.ParseError:
        return FunctionCall("", {}, malformed_input=True)

    if root.tag != "invoke":
        return FunctionCall("", {}, malformed_input=True)

    function_name = root.attrib.get("name", "")
    if not function_name:
        return FunctionCall("", {}, malformed_input=True)

    # Extract 'parameter' fields
    arguments: dict[str, Any] = {}
    for param in root.findall("parameter"):
        key = param.attrib.get("name")
        if not key:
            continue
        text = param.text or ""
        arguments[key] = parse_value(text)

    return FunctionCall(function_name=function_name, arguments=arguments,
                        malformed_input=malformed)


def multi_formatter(raw_output: str) -> ParsedOutput:
    parsers = [format_json, format_xml, format_python]
    for parser in parsers:
        result: ParsedOutput = parser(raw_output)
        if result.interpreted:
            return result
    return UnparsedOutput(raw_output, malformed_input=True)


if __name__ == "__main__":
    # Test FunctionCall class
    print("Class test:")
    name = "list_files"
    args = {"directory": "src/sandbox/", "pattern": "*.py", "max_values": 3}

    fn = FunctionCall(name, args)
    print(fn)
    print()

    # Test python parsing
    print("Python parsing test:")
    python_content = """ This is the code:
```python
print("Hello world")
print()
```
Goodbye :)
"""

    code = format_python(python_content)
    print(code)
    print()

    # Test JSON parsing
    print("JSON parsing test:")
    json_content = """ This is the function call:
<tool_call>
{"name": "sum",
"arguments": {"a": 1, "b": 2}}
</tool_call>
"""
    call = format_json(json_content)
    print(call)
    print()

    # Test XML parsing
    print("XML parsing test:")
    xml_content = """ This is the function call:
<invoke name="read_file">
<parameter name="filepath">/testbed/src/module.py</parameter>
<parameter name="start_line">1</parameter>
</invoke>
"""
    call = format_xml(xml_content)
    print(call)
    print()

    # Test multi-format support
    print("Multi-format test:")
    content = multi_formatter(python_content)
    print(content)
    print()
    content = multi_formatter(json_content)
    print(content)
    print()
    content = multi_formatter(xml_content)
    print(content)
    print()
    content = multi_formatter("adaodha obsfbso fadav fai")
    print(content)
    print()
