"""Faithful Pydantic v2 mirror of Reonic's checklist.types.ts schema."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

ChecklistParentType = Literal[
    "h360Request",
    "h360Offer",
    "h360Installation",
    "b360Request",
    "b360Offer",
    "b360Installation",
    "electricalRequest",
    "electricalOffer",
    "electricalInstallation",
]

AllowedAttachmentType = Literal["Image", "Pdf", "Video", "Both", "All"]

SigningPersonType = Literal["User", "Customer", "Other"]

ChecklistItemType = Literal[
    "Checkbox",
    "Radio",
    "Image",
    "Freetext",
    "Signature",
    "Title",
    "Description",
    "PlannedLayout",
    "Datasheets",
    "ComponentList",
    "CircuitPlan",
]

SolarComponentType = Literal[
    "Module",
    "AccessoryToModule",
    "ModuleFrameConstruction",
    "Inverter",
    "AccessoryToInverter",
    "Microinverter",
    "Optimizer",
    "VirtualBattery",
    "BatteryStorage",
    "AccessoryToBatteryStorage",
    "AllInOneEnergyStorageSystem",
    "Wallbox",
    "AccessoryToWallbox",
    "Heatpump",
    "AirHeatpump",
    "WarmwaterHeatpump",
    "AccessoryToHeatpump",
    "HeatingStorage",
    "WarmwaterStorage",
    "HeatingRod",
    "Radiator",
    "IndoorUnitAirHeatpump",
    "ServiceFee",
    "InstallationFee",
    "McsMountingSystem",
    "HeatpumpPipe",
    "Other",
]

SolarOptionComponentDrawType = Literal[
    "Chimney",
    "Dormer",
    "FullDormer",
    "TriangleLeft",
    "TriangleRight",
    "Roof",
    "CustomBackgroundImage",
    "PanelArea",
    "PanelAreaHorizontal",
    "PanelAreaHorizontalTwoSided",
    "Measurement",
    "NoPanelArea",
    "NoPanelAreaPolygon",
    "Tree",
    "Window",
    "BackgroundImage",
    "Panel",
    "HeatPump",
    "Parcel",
    "String",
    "Inverter",
    "Microinverter",
]


class _ReonicBaseModel(BaseModel):
    """Base configuration accepting camelCase and snake_case inputs cleanly."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class PartFilledCondition(_ReonicBaseModel):
    """Condition predicate referencing an earlier Checkbox, Radio, or Image part."""

    type: Literal["partFilled"] = "partFilled"
    filled: bool
    itemId: str = Field(validation_alias=AliasChoices("itemId", "item_id"))
    partId: str = Field(validation_alias=AliasChoices("partId", "part_id"))


class ConditionalAction(_ReonicBaseModel):
    """Show/hide rule attached to a block, segment, or item."""

    action: Literal["show", "hide"]
    condition: PartFilledCondition


class _ItemBase(_ReonicBaseModel):
    """Common base shared by every Reonic ChecklistItem variant."""

    id: str
    conditionalAction: ConditionalAction | None = Field(
        default=None,
        validation_alias=AliasChoices("conditionalAction", "conditional_action"),
    )


class CheckboxPart(_ReonicBaseModel):
    """Independent checkbox task within a CheckboxItem."""

    id: str
    text: str
    required: bool


class CheckboxItem(_ItemBase):
    """Multi-task checkbox checklist item."""

    type: Literal["Checkbox"] = "Checkbox"
    title: str
    description: str = ""
    parts: list[CheckboxPart]


class RadioPart(_ReonicBaseModel):
    """Single option within a RadioItem."""

    id: str
    text: str


class RadioItem(_ItemBase):
    """Single-choice radio or dropdown checklist item."""

    type: Literal["Radio"] = "Radio"
    title: str
    description: str = ""
    required: bool
    isDropdown: bool = Field(
        default=False,
        validation_alias=AliasChoices("isDropdown", "is_dropdown"),
    )
    parts: list[RadioPart]


class ImagePart(_ReonicBaseModel):
    """Independent photo/file upload slot within an ImageItem."""

    id: str
    title: str
    description: str = ""
    required: bool
    maxAttachments: int = Field(
        ge=1,
        le=50,
        validation_alias=AliasChoices("maxAttachments", "max_attachments"),
    )
    allowedAttachmentType: AllowedAttachmentType = Field(
        validation_alias=AliasChoices("allowedAttachmentType", "allowed_attachment_type"),
    )


class ImageItem(_ItemBase):
    """Image/document upload container with one or more independent ImagePart slots."""

    type: Literal["Image"] = "Image"
    title: str
    description: str = ""
    parts: list[ImagePart]


class FreetextItem(_ItemBase):
    """Open Markdown text answer item."""

    type: Literal["Freetext"] = "Freetext"
    title: str
    description: str = ""
    required: bool
    rows: int = Field(default=3, ge=1)
    isSingleLine: bool = Field(
        default=False,
        validation_alias=AliasChoices("isSingleLine", "is_single_line"),
    )


class SignatureItem(_ItemBase):
    """Human sign-off item; never auto-filled by AI or D3 priors."""

    type: Literal["Signature"] = "Signature"
    title: str
    description: str = ""
    required: bool
    locksSegment: bool = Field(
        default=False,
        validation_alias=AliasChoices("locksSegment", "locks_segment"),
    )
    signingPersonType: SigningPersonType = Field(
        validation_alias=AliasChoices("signingPersonType", "signing_person_type"),
    )


class TitleItem(_ItemBase):
    """Display-only heading item."""

    type: Literal["Title"] = "Title"
    title: str


class DescriptionItem(_ItemBase):
    """Display-only explanatory instruction item."""

    type: Literal["Description"] = "Description"
    title: str
    description: str = ""


class PlannedLayoutItem(_ItemBase):
    """Display-only planned roof layout (h360Installation)."""

    type: Literal["PlannedLayout"] = "PlannedLayout"
    title: str
    itemsToShow: list[SolarOptionComponentDrawType] = Field(
        default_factory=list,
        validation_alias=AliasChoices("itemsToShow", "items_to_show"),
    )


class DatasheetsItem(_ItemBase):
    """Display-only component datasheets/warranties/instructions (h360Installation)."""

    type: Literal["Datasheets"] = "Datasheets"
    title: str
    datasheetItemsToShow: list[SolarComponentType] = Field(
        default_factory=list,
        validation_alias=AliasChoices("datasheetItemsToShow", "datasheet_items_to_show"),
    )
    warrantyItemsToShow: list[SolarComponentType] = Field(
        default_factory=list,
        validation_alias=AliasChoices("warrantyItemsToShow", "warranty_items_to_show"),
    )
    instructionItemsToShow: list[SolarComponentType] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "instructionItemsToShow", "instruction_items_to_show"
        ),
    )


class ComponentListItem(_ItemBase):
    """Display-only planned component list (h360Installation)."""

    type: Literal["ComponentList"] = "ComponentList"
    title: str
    itemsToShow: list[SolarComponentType] = Field(
        default_factory=list,
        validation_alias=AliasChoices("itemsToShow", "items_to_show"),
    )


class CircuitPlanItem(_ItemBase):
    """Display-only electrical circuit diagram (h360Installation)."""

    type: Literal["CircuitPlan"] = "CircuitPlan"
    title: str


ChecklistItem = Annotated[
    CheckboxItem
    | RadioItem
    | ImageItem
    | FreetextItem
    | SignatureItem
    | TitleItem
    | DescriptionItem
    | PlannedLayoutItem
    | DatasheetsItem
    | ComponentListItem
    | CircuitPlanItem,
    Field(discriminator="type"),
]


class ChecklistSegment(_ReonicBaseModel):
    """Ordered group of items completed together once required tasks are satisfied."""

    name: str
    textColor: str = Field(
        validation_alias=AliasChoices("textColor", "text_color"),
    )
    backgroundColor: str = Field(
        validation_alias=AliasChoices("backgroundColor", "background_color"),
    )
    conditionalAction: ConditionalAction | None = Field(
        default=None,
        validation_alias=AliasChoices("conditionalAction", "conditional_action"),
    )
    items: list[ChecklistItem]


class ChecklistBlock(_ReonicBaseModel):
    """Top-level section of a Reonic checklist template."""

    name: str
    textColor: str = Field(
        validation_alias=AliasChoices("textColor", "text_color"),
    )
    backgroundColor: str = Field(
        validation_alias=AliasChoices("backgroundColor", "background_color"),
    )
    conditionalAction: ConditionalAction | None = Field(
        default=None,
        validation_alias=AliasChoices("conditionalAction", "conditional_action"),
    )
    segments: list[ChecklistSegment]


class Checklist(_ReonicBaseModel):
    """Root Reonic checklist template mirroring checklist.types.ts."""

    name: str | None = Field(default=None, max_length=128)
    type: ChecklistParentType
    blocks: list[ChecklistBlock]
