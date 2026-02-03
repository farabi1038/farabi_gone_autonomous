"""MCP-UI Support - Rich UI components for MCP interactions."""

import json
import logging
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Callable

logger = logging.getLogger(__name__)


class UIComponentType(str, Enum):
    """Types of MCP-UI components."""
    TEXT = "text"
    IMAGE = "image"
    BUTTON = "button"
    FORM = "form"
    TABLE = "table"
    CHART = "chart"
    CODE = "code"
    MARKDOWN = "markdown"
    CARD = "card"
    LIST = "list"
    PROGRESS = "progress"
    ALERT = "alert"
    TABS = "tabs"
    ACCORDION = "accordion"
    CAROUSEL = "carousel"


@dataclass
class UIComponent:
    """A UI component for MCP-UI rendering."""
    type: UIComponentType
    id: str = ""
    props: dict = field(default_factory=dict)
    children: list["UIComponent"] = field(default_factory=list)
    actions: list[dict] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "id": self.id,
            "props": self.props,
            "children": [c.to_dict() for c in self.children],
            "actions": self.actions,
        }


@dataclass
class UIAction:
    """An action that can be triggered from UI."""
    id: str
    label: str
    type: str = "button"  # button, link, submit
    handler: str = ""  # Tool name to call
    params: dict = field(default_factory=dict)
    confirm: str = ""  # Confirmation message


class MCPUIBuilder:
    """Builder for creating MCP-UI components."""
    
    def __init__(self):
        self._components: list[UIComponent] = []
        self._id_counter = 0
    
    def _next_id(self, prefix: str = "ui") -> str:
        self._id_counter += 1
        return f"{prefix}_{self._id_counter}"
    
    def text(self, content: str, style: dict = None) -> "MCPUIBuilder":
        """Add a text component."""
        self._components.append(UIComponent(
            type=UIComponentType.TEXT,
            id=self._next_id("text"),
            props={"content": content, "style": style or {}},
        ))
        return self
    
    def markdown(self, content: str) -> "MCPUIBuilder":
        """Add a markdown component."""
        self._components.append(UIComponent(
            type=UIComponentType.MARKDOWN,
            id=self._next_id("md"),
            props={"content": content},
        ))
        return self
    
    def image(self, src: str, alt: str = "", width: int = None, height: int = None) -> "MCPUIBuilder":
        """Add an image component."""
        props = {"src": src, "alt": alt}
        if width:
            props["width"] = width
        if height:
            props["height"] = height
        self._components.append(UIComponent(
            type=UIComponentType.IMAGE,
            id=self._next_id("img"),
            props=props,
        ))
        return self
    
    def button(self, label: str, action: str, params: dict = None, 
               variant: str = "primary", confirm: str = None) -> "MCPUIBuilder":
        """Add a button component."""
        self._components.append(UIComponent(
            type=UIComponentType.BUTTON,
            id=self._next_id("btn"),
            props={"label": label, "variant": variant},
            actions=[{
                "type": "click",
                "handler": action,
                "params": params or {},
                "confirm": confirm,
            }],
        ))
        return self
    
    def code(self, content: str, language: str = "python", 
             line_numbers: bool = True) -> "MCPUIBuilder":
        """Add a code block component."""
        self._components.append(UIComponent(
            type=UIComponentType.CODE,
            id=self._next_id("code"),
            props={
                "content": content,
                "language": language,
                "lineNumbers": line_numbers,
            },
        ))
        return self
    
    def table(self, headers: list[str], rows: list[list[Any]], 
              sortable: bool = False, filterable: bool = False) -> "MCPUIBuilder":
        """Add a table component."""
        self._components.append(UIComponent(
            type=UIComponentType.TABLE,
            id=self._next_id("table"),
            props={
                "headers": headers,
                "rows": rows,
                "sortable": sortable,
                "filterable": filterable,
            },
        ))
        return self
    
    def card(self, title: str, content: str = "", image: str = None,
             actions: list[dict] = None) -> "MCPUIBuilder":
        """Add a card component."""
        props = {"title": title, "content": content}
        if image:
            props["image"] = image
        self._components.append(UIComponent(
            type=UIComponentType.CARD,
            id=self._next_id("card"),
            props=props,
            actions=actions or [],
        ))
        return self
    
    def list_items(self, items: list[dict], ordered: bool = False) -> "MCPUIBuilder":
        """Add a list component."""
        self._components.append(UIComponent(
            type=UIComponentType.LIST,
            id=self._next_id("list"),
            props={"items": items, "ordered": ordered},
        ))
        return self
    
    def progress(self, value: int, max_value: int = 100, 
                 label: str = "", show_percentage: bool = True) -> "MCPUIBuilder":
        """Add a progress bar component."""
        self._components.append(UIComponent(
            type=UIComponentType.PROGRESS,
            id=self._next_id("progress"),
            props={
                "value": value,
                "max": max_value,
                "label": label,
                "showPercentage": show_percentage,
            },
        ))
        return self
    
    def alert(self, message: str, type: str = "info", 
              dismissible: bool = True) -> "MCPUIBuilder":
        """Add an alert component."""
        self._components.append(UIComponent(
            type=UIComponentType.ALERT,
            id=self._next_id("alert"),
            props={
                "message": message,
                "type": type,  # info, success, warning, error
                "dismissible": dismissible,
            },
        ))
        return self
    
    def chart(self, chart_type: str, data: dict, options: dict = None) -> "MCPUIBuilder":
        """Add a chart component."""
        self._components.append(UIComponent(
            type=UIComponentType.CHART,
            id=self._next_id("chart"),
            props={
                "chartType": chart_type,  # line, bar, pie, doughnut
                "data": data,
                "options": options or {},
            },
        ))
        return self
    
    def form(self, fields: list[dict], submit_action: str,
             submit_label: str = "Submit") -> "MCPUIBuilder":
        """Add a form component.
        
        Fields format: [{"name": "email", "type": "email", "label": "Email", "required": True}]
        """
        self._components.append(UIComponent(
            type=UIComponentType.FORM,
            id=self._next_id("form"),
            props={
                "fields": fields,
                "submitLabel": submit_label,
            },
            actions=[{
                "type": "submit",
                "handler": submit_action,
            }],
        ))
        return self
    
    def tabs(self, tabs: list[dict]) -> "MCPUIBuilder":
        """Add a tabs component.
        
        Tabs format: [{"id": "tab1", "label": "Tab 1", "content": "..."}]
        """
        self._components.append(UIComponent(
            type=UIComponentType.TABS,
            id=self._next_id("tabs"),
            props={"tabs": tabs},
        ))
        return self
    
    def carousel(self, items: list[dict], auto_play: bool = False,
                 interval: int = 5000) -> "MCPUIBuilder":
        """Add a carousel component."""
        self._components.append(UIComponent(
            type=UIComponentType.CAROUSEL,
            id=self._next_id("carousel"),
            props={
                "items": items,
                "autoPlay": auto_play,
                "interval": interval,
            },
        ))
        return self
    
    def build(self) -> list[dict]:
        """Build and return the UI components."""
        return [c.to_dict() for c in self._components]
    
    def to_mcp_content(self) -> list[dict]:
        """Convert to MCP content format."""
        return [{
            "type": "ui",
            "ui": self.build(),
        }]


class MCPUIRenderer:
    """Renders MCP-UI components to different formats."""
    
    @staticmethod
    def to_html(components: list[dict]) -> str:
        """Render components to HTML."""
        html_parts = []
        
        for comp in components:
            comp_type = comp.get("type")
            props = comp.get("props", {})
            
            if comp_type == "text":
                style = props.get("style", {})
                style_str = "; ".join(f"{k}: {v}" for k, v in style.items())
                html_parts.append(f'<p style="{style_str}">{props.get("content", "")}</p>')
            
            elif comp_type == "markdown":
                html_parts.append(f'<div class="markdown">{props.get("content", "")}</div>')
            
            elif comp_type == "image":
                html_parts.append(
                    f'<img src="{props.get("src", "")}" alt="{props.get("alt", "")}" '
                    f'width="{props.get("width", "auto")}" height="{props.get("height", "auto")}" />'
                )
            
            elif comp_type == "button":
                variant = props.get("variant", "primary")
                html_parts.append(
                    f'<button class="btn btn-{variant}" data-action="{comp.get("actions", [{}])[0].get("handler", "")}">'
                    f'{props.get("label", "Button")}</button>'
                )
            
            elif comp_type == "code":
                lang = props.get("language", "")
                html_parts.append(
                    f'<pre><code class="language-{lang}">{props.get("content", "")}</code></pre>'
                )
            
            elif comp_type == "table":
                headers = props.get("headers", [])
                rows = props.get("rows", [])
                table_html = "<table><thead><tr>"
                table_html += "".join(f"<th>{h}</th>" for h in headers)
                table_html += "</tr></thead><tbody>"
                for row in rows:
                    table_html += "<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>"
                table_html += "</tbody></table>"
                html_parts.append(table_html)
            
            elif comp_type == "alert":
                alert_type = props.get("type", "info")
                html_parts.append(
                    f'<div class="alert alert-{alert_type}">{props.get("message", "")}</div>'
                )
            
            elif comp_type == "progress":
                value = props.get("value", 0)
                max_val = props.get("max", 100)
                pct = int((value / max_val) * 100)
                html_parts.append(
                    f'<div class="progress"><div class="progress-bar" style="width: {pct}%">'
                    f'{pct}%</div></div>'
                )
            
            elif comp_type == "card":
                card_html = f'<div class="card"><h3>{props.get("title", "")}</h3>'
                if props.get("image"):
                    card_html += f'<img src="{props["image"]}" />'
                card_html += f'<p>{props.get("content", "")}</p></div>'
                html_parts.append(card_html)
        
        return "\n".join(html_parts)
    
    @staticmethod
    def to_terminal(components: list[dict]) -> str:
        """Render components to terminal-friendly text."""
        lines = []
        
        for comp in components:
            comp_type = comp.get("type")
            props = comp.get("props", {})
            
            if comp_type == "text":
                lines.append(props.get("content", ""))
            
            elif comp_type == "markdown":
                lines.append(props.get("content", ""))
            
            elif comp_type == "code":
                lang = props.get("language", "")
                lines.append(f"```{lang}")
                lines.append(props.get("content", ""))
                lines.append("```")
            
            elif comp_type == "table":
                headers = props.get("headers", [])
                rows = props.get("rows", [])
                # Simple ASCII table
                col_widths = [max(len(str(h)), max(len(str(r[i])) for r in rows) if rows else 0) 
                              for i, h in enumerate(headers)]
                header_line = " | ".join(h.ljust(col_widths[i]) for i, h in enumerate(headers))
                sep_line = "-+-".join("-" * w for w in col_widths)
                lines.append(header_line)
                lines.append(sep_line)
                for row in rows:
                    lines.append(" | ".join(str(c).ljust(col_widths[i]) for i, c in enumerate(row)))
            
            elif comp_type == "alert":
                alert_type = props.get("type", "info").upper()
                lines.append(f"[{alert_type}] {props.get('message', '')}")
            
            elif comp_type == "progress":
                value = props.get("value", 0)
                max_val = props.get("max", 100)
                pct = int((value / max_val) * 100)
                bar_width = 20
                filled = int(bar_width * pct / 100)
                bar = "█" * filled + "░" * (bar_width - filled)
                lines.append(f"[{bar}] {pct}%")
            
            elif comp_type == "button":
                lines.append(f"[{props.get('label', 'Button')}]")
            
            elif comp_type == "card":
                lines.append(f"┌─ {props.get('title', '')} ─┐")
                lines.append(f"│ {props.get('content', '')}")
                lines.append("└" + "─" * 20 + "┘")
        
        return "\n".join(lines)
