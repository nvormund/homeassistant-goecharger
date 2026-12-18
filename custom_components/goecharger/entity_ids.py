"""Generate valid entity IDs without changing registry identity."""
from homeassistant.util import slugify

from .const import DOMAIN


def charger_entity_id(platform: str, charger_name: str, attribute: str) -> str:
    """Slugify only the object ID, retaining the existing domain and prefix."""
    return f"{platform}.{slugify(f'{DOMAIN}_{charger_name}_{attribute}')}"
