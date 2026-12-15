"""Pydantic data models and Rules Engine for UML and ERD diagrams."""

import uuid
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, model_validator

# Base Node with auto-generated unique XMI ID
class BaseNode(BaseModel):
    """Base architectural node carrying an XML-valid unique XMI ID, docs, and optional VP 1-to-1 styling/metadata."""

    id: str = Field(default_factory=lambda: "xmi_" + uuid.uuid4().hex)
    description: str = Field(default="", description="Description or documentation text for Open Specification")
    style: dict[str, Any] = Field(default_factory=dict, description="Optional 1-to-1 Visual Paradigm visual style (fill, fill_gradient, line, font, compartments, etc.)")
    stereotypes: list[str] = Field(default_factory=list, description="Optional UML/VP stereotypes applied to the model element")
    tagged_values: dict[str, Any] = Field(default_factory=dict, description="Optional key-value Tagged Values on the model element")
    vp_properties: dict[str, Any] = Field(default_factory=dict, description="Optional native Visual Paradigm OpenAPI model properties")


# ---------------------------------------------------------
# 1. UML Class Diagram Models
# ---------------------------------------------------------

ClassRelationType = Literal[
    "Association",
    "Generalization",
    "Composition",
    "Aggregation",
    "Dependency",
    "Usage",
    "Realization",
    "PackageImport",
    "PackageMerge",
    "ElementImport",
    "Containment",
]

VisibilityType = Literal["public", "private", "protected", "package"]
ParamDirectionType = Literal["in", "out", "inout", "return"]
ClassElementType = Literal[
    "Class",
    "Interface",
    "Enumeration",
    "DataType",
    "PrimitiveType",
    "Signal",
    "AssociationClass",
]


class AttributeModel(BaseNode):
    """Represents a UML class attribute/property."""

    name: str = Field(..., min_length=1, description="Attribute name")
    type: str = Field(default="string", description="Data type")
    visibility: VisibilityType = Field(default="public", description="Visibility level")
    multiplicity: str = Field(default="", description="Multiplicity (e.g. '1', '0..1', '*')")
    is_static: bool = Field(default=False, description="Classifier-scoped (static) attribute")
    is_readonly: bool = Field(default=False, description="Read-only / final attribute")
    is_derived: bool = Field(default=False, description="Derived attribute (/name)")
    default_value: str = Field(default="", description="Initial / default value expression")


class MethodParam(BaseNode):
    """Represents a method parameter."""

    name: str = Field(..., min_length=1, description="Parameter name")
    type: str = Field(default="string", description="Parameter data type")
    direction: ParamDirectionType = Field(default="in", description="Parameter direction (in/out/inout/return)")


class MethodModel(BaseNode):
    """Represents a UML class method/operation."""

    name: str = Field(..., min_length=1, description="Method name")
    return_type: str = Field(default="void", description="Return type")
    visibility: VisibilityType = Field(default="public", description="Visibility level")
    is_abstract: bool = Field(default=False, description="Abstract operation")
    is_static: bool = Field(default=False, description="Static operation")
    params: list[MethodParam] = Field(default_factory=list, description="Method parameter list")


class ClassNode(BaseNode):
    """Represents a UML Class, Interface, Enumeration, DataType, PrimitiveType, Signal, or AssociationClass."""

    name: str = Field(..., min_length=1, description="Class name")
    is_abstract: bool = Field(default=False, description="Whether the class is abstract")
    is_leaf: bool = Field(default=False, description="Whether the class is final/leaf (cannot be subclassed)")
    is_active: bool = Field(default=False, description="Whether the class is an active class")
    element_type: ClassElementType = Field(default="Class", description="Class, Interface, Enumeration, DataType, PrimitiveType, Signal, or AssociationClass")
    package_id: Optional[str] = Field(default=None, description="Optional parent package ID")
    attributes: list[AttributeModel] = Field(default_factory=list, description="Class attributes")
    methods: list[MethodModel] = Field(default_factory=list, description="Class operations")
    literals: list[str] = Field(default_factory=list, description="Enumeration literals when element_type='Enumeration'")
    template_params: list[str] = Field(default_factory=list, description="Generic template parameters (e.g. ['T', 'K'])")

    @model_validator(mode="after")
    def validate_interface_rules(self) -> "ClassNode":
        if self.element_type == "Interface":
            for attr in self.attributes:
                if attr.visibility == "private":
                    raise ValueError(
                        f"UML Rule Violation: Interface '{self.name}' cannot contain private attributes."
                    )
        return self


class PackageNode(BaseNode):
    """Represents a UML Package namespace that can contain classes and subpackages."""

    name: str = Field(..., min_length=1, description="Package name")
    parent_package_id: Optional[str] = Field(default=None, description="ID of parent package if nested")
    child_package_ids: list[str] = Field(default_factory=list, description="IDs of nested packages")
    class_ids: list[str] = Field(default_factory=list, description="IDs of classes contained in this package")


# Backwards compatibility alias
ClassModel = ClassNode
PackageModel = PackageNode


# ---------------------------------------------------------
# 2. ER Diagram Models
# ---------------------------------------------------------

ERRelationType = Literal["1:1", "1:N", "M:N"]


class ColumnModel(BaseNode):
    """Represents an entity/table column (supports composite PK, defaults, check constraints, id generators)."""

    name: str = Field(..., min_length=1, description="Column name")
    type: str = Field(default="VARCHAR", description="Column SQL / primitive data type")
    is_pk: bool = Field(default=False, description="Flag indicating Primary Key constraint")
    is_fk: bool = Field(default=False, description="Flag indicating Foreign Key constraint")
    is_unique: bool = Field(default=False, description="Flag indicating Unique constraint")
    length: Optional[int] = Field(default=None, description="Optional length or precision (e.g. 255)")
    scale: Optional[int] = Field(default=None, description="Optional numeric scale (e.g. 2 for numeric(15, 2))")
    is_nullable: bool = Field(default=True, description="Whether column allows NULL values")
    default_value: str = Field(default="", description="Optional SQL default value expression")
    check_constraint: str = Field(default="", description="Optional column-level CHECK constraint")
    id_generator: str = Field(default="", description="Optional PK generator (native, identity, sequence, uuid, increment)")
    unsigned: bool = Field(default=False, description="Unsigned numeric column")

    @model_validator(mode="before")
    @classmethod
    def handle_pk_fk_aliases(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "is_primary_key" in data and "is_pk" not in data:
                data["is_pk"] = data["is_primary_key"]
            if "is_foreign_key" in data and "is_fk" not in data:
                data["is_fk"] = data["is_foreign_key"]
            if "unique" in data and "is_unique" not in data:
                data["is_unique"] = data["unique"]
            if "default" in data and "default_value" not in data:
                data["default_value"] = str(data["default"])
        return data

    @property
    def is_primary_key(self) -> bool:
        return self.is_pk

    @property
    def is_foreign_key(self) -> bool:
        return self.is_fk

    @model_validator(mode="after")
    def validate_pk_not_nullable(self) -> "ColumnModel":
        if self.is_pk:
            self.is_nullable = False
            self.is_unique = False  # Primary Key is inherently unique; suppress redundant unique index
        return self


class DBIndexModel(BaseNode):
    """Represents a database index on an ERD table."""

    name: str = Field(..., min_length=1, description="Index name")
    columns: list[str] = Field(default_factory=list, description="Indexed column names")
    is_unique: bool = Field(default=False, description="Whether this is a UNIQUE index")


class DBTriggerModel(BaseNode):
    """Represents a database trigger attached to an ERD table or trigger container."""

    name: str = Field(..., min_length=1, description="Trigger name")
    timing: str = Field(default="AFTER", description="BEFORE, AFTER, or INSTEAD OF")
    events: str = Field(default="INSERT", description="INSERT, UPDATE, DELETE, or comma-separated")
    statement: str = Field(default="", description="Trigger SQL body / CREATE TRIGGER statement")


class EntityNode(BaseNode):
    """Represents an ER entity / table (conceptual, logical, or physical)."""

    name: str = Field(..., min_length=1, description="Entity name")
    schema_name: str = Field(default="", description="Optional database schema (e.g. 'public', 'billing')")
    data_model: Literal["conceptual", "logical", "physical"] = Field(default="physical", description="ERD modeling level")
    columns: list[ColumnModel] = Field(default_factory=list, description="Entity columns")
    indexes: list[DBIndexModel] = Field(default_factory=list, description="Database indexes on this table")
    triggers: list[DBTriggerModel] = Field(default_factory=list, description="Database triggers on this table")
    check_constraints: list[str] = Field(default_factory=list, description="Table-level CHECK expressions")
    ddl_clauses: str = Field(default="", description="Extra DDL clauses (e.g. PARTITION BY RANGE)")

    def has_foreign_key(self) -> bool:
        return any(col.is_fk for col in self.columns)

    def has_primary_key(self) -> bool:
        return any(col.is_pk for col in self.columns)


class DBViewNode(BaseNode):
    """Represents a SQL Database View on an ER Diagram."""

    name: str = Field(..., min_length=1, description="View name")
    sql: str = Field(default="", description="SELECT / CREATE VIEW SQL statement")
    columns: list[ColumnModel] = Field(default_factory=list, description="Projected view columns")
    source_tables: list[str] = Field(default_factory=list, description="Referenced base table names")


class DBProcedureNode(BaseNode):
    """Represents a Stored Procedure or Database Function container entry on an ER Diagram."""

    name: str = Field(..., min_length=1, description="Procedure or function name")
    kind: Literal["procedure", "function"] = Field(default="procedure", description="procedure or function")
    params: list[str] = Field(default_factory=list, description="Parameter list (e.g. 'IN user_id INT')")
    return_type: str = Field(default="", description="Return SQL type for functions")
    statement: str = Field(default="", description="SQL body / CREATE statement")


class DBSequenceNode(BaseNode):
    """Represents a Database Sequence on an ER Diagram."""

    name: str = Field(..., min_length=1, description="Sequence name")
    start_with: str = Field(default="1", description="Starting value")
    increment_by: str = Field(default="1", description="Increment step")
    min_value: str = Field(default="", description="Optional minimum value")
    max_value: str = Field(default="", description="Optional maximum value")


# Backwards compatibility alias
EntityModel = EntityNode


# ---------------------------------------------------------
# 3. Use Case Diagram Models
# ---------------------------------------------------------

UCRelationType = Literal["Association", "Include", "Extend", "Generalization"]


class ActorNode(BaseNode):
    """Represents an external Actor in a Use Case diagram."""

    name: str = Field(..., min_length=1, description="Actor name")


class UseCaseNode(BaseNode):
    """Represents a Use Case."""

    name: str = Field(..., min_length=1, description="Use Case name")


# Backwards compatibility aliases
ActorModel = ActorNode
UseCaseModel = UseCaseNode


# ---------------------------------------------------------
# 4. State Machine Diagram Models
# ---------------------------------------------------------

StateType = Literal[
    "Initial",
    "State",
    "Final",
    "Choice",
    "Junction",
    "Fork",
    "Join",
    "ShallowHistory",
    "DeepHistory",
    "EntryPoint",
    "ExitPoint",
    "Terminate",
    "Submachine",
    "Region",
]


class StateNode(BaseNode):
    """Represents any UML 2.5 State Machine vertex (states, composite/orthogonal regions, pseudostates, submachines)."""

    name: str = Field(..., min_length=1, description="State name")
    type: StateType = Field(default="State", description="State vertex type")
    parent_state_id: Optional[str] = Field(default=None, description="Optional parent composite state or region ID")
    entry_action: str = Field(default="", description="Behavior executed upon state entry (entry / action)")
    do_activity: str = Field(default="", description="Ongoing activity executed while in state (do / activity)")
    exit_action: str = Field(default="", description="Behavior executed upon state exit (exit / action)")
    internal_transitions: list[str] = Field(default_factory=list, description="Optional internal transitions inside the state")


# Backwards compatibility alias
StateModel = StateNode


# ---------------------------------------------------------
# 5. General Relationships & Rules Engine
# ---------------------------------------------------------

class RelationModel(BaseNode):
    """Represents a relationship or connection between two nodes."""

    name: str = Field(default="", description="Relationship name or label")
    source_id: str = Field(..., description="Source node ID")
    target_id: str = Field(..., description="Target node ID")
    type: str = Field(default="Association", description="Relationship type")
    source_multiplicity: str = Field(default="", description="Multiplicity at source end (e.g. '0..1', '1', '*')")
    target_multiplicity: str = Field(default="", description="Multiplicity at target end (e.g. '0..1', '1', '*')")
    trigger_event: str = Field(default="", description="Trigger event name for state transitions")
    guard_condition: str = Field(default="", description="Optional guard condition expression, e.g. '[balance >= total]'")
    effect: str = Field(default="", description="Optional transition effect action (trigger [guard] / effect)")
    extension_point: str = Field(default="", description="Named extension point for UML Use Case <<extend>> relationships")
    condition: str = Field(default="", description="Optional condition for <<extend>> or constraint")
    source_role: str = Field(default="", description="Optional role name at source end")
    target_role: str = Field(default="", description="Optional role name at target end")
    identifying: bool = Field(default=False, description="ERD identifying (solid) vs non-identifying (dashed) foreign key")
    on_delete: str = Field(default="", description="ERD ON DELETE action (CASCADE, SET NULL, RESTRICT, NO ACTION)")
    on_update: str = Field(default="", description="ERD ON UPDATE action (CASCADE, SET NULL, RESTRICT, NO ACTION)")
    constraint_name: str = Field(default="", description="Optional explicit FK/constraint name")
    bidirectional: bool = Field(default=False, description="Optional bidirectional flow flag (e.g. DFD DataFlow)")

    @model_validator(mode="after")
    def validate_rules(self) -> "RelationModel":
        # 1. No self-referencing relationship for hierarchy/extensions
        if self.type in ("Generalization", "Include", "Extend") and self.source_id == self.target_id:
            raise ValueError(
                f"UML Rule Violation: Element cannot have a self-referencing '{self.type}' relationship."
            )

        # 2. Context-aware validation via ProjectState if available
        try:
            try:
                from core.state import state
            except ImportError:
                from .state import state

            # Rule: Include / Extend only allowed between UseCaseNode
            if self.type in ("Include", "Extend"):
                src_node = state.find_node_by_id(self.source_id)
                tgt_node = state.find_node_by_id(self.target_id)
                if src_node is not None and not isinstance(src_node, UseCaseNode):
                    raise ValueError(
                        f"UML Rule Violation: '{self.type}' relationship source must be a UseCaseNode, "
                        f"got '{type(src_node).__name__}' ('{getattr(src_node, 'name', self.source_id)}')."
                    )
                if tgt_node is not None and not isinstance(tgt_node, UseCaseNode):
                    raise ValueError(
                        f"UML Rule Violation: '{self.type}' relationship target must be a UseCaseNode, "
                        f"got '{type(tgt_node).__name__}' ('{getattr(tgt_node, 'name', self.target_id)}')."
                    )

            # Rule: 1:N in ERD requires target entity to have at least one foreign key column
            if self.type == "1:N":
                tgt_node = state.find_node_by_id(self.target_id)
                if tgt_node is not None and isinstance(tgt_node, EntityNode):
                    if not tgt_node.has_foreign_key():
                        raise ValueError(
                            f"ERD Rule Violation: Relation 1:N requires target entity '{tgt_node.name}' "
                            f"to have at least one Foreign Key column defined (is_fk=True)."
                        )
            elif self.type in ("N:1", "M:1"):
                src_node = state.find_node_by_id(self.source_id)
                if src_node is not None and isinstance(src_node, EntityNode):
                    if not src_node.has_foreign_key():
                        raise ValueError(
                            f"ERD Rule Violation: Relation N:1 requires source entity '{src_node.name}' "
                            f"to have at least one Foreign Key column defined (is_fk=True)."
                        )

            # Rule: Cyclic inheritance detection
            if self.type == "Generalization":
                if state.would_cause_inheritance_cycle(self.source_id, self.target_id):
                    src_cls = state.find_class(self.source_id)
                    tgt_cls = state.find_class(self.target_id)
                    src_name = src_cls.name if src_cls else self.source_id
                    tgt_name = tgt_cls.name if tgt_cls else self.target_id
                    raise ValueError(
                        f"UML Rule Violation: Cyclic inheritance detected! "
                        f"Class '{src_name}' cannot inherit from '{tgt_name}' because an inheritance loop would be formed."
                    )
        except ImportError:
            pass

        return self


# ---------------------------------------------------------
# 6. Universal Diagram Elements (Notes & Boundaries)
# ---------------------------------------------------------

class NoteNode(BaseNode):
    """Represents an architectural annotation Note (yellow sticky comment) on diagrams."""

    name: str = Field(default="Note", description="Note label")
    text: str = Field(..., min_length=1, description="Text content of the note")
    target_id: Optional[str] = Field(default=None, description="Optional ID of model element linked via Anchor")


class ConstraintNode(BaseNode):
    """Universal UML/ERD Constraint ({xor}, {ordered}, OCL) attachable to one or more elements."""

    name: str = Field(default="Constraint", description="Constraint label")
    expression: str = Field(..., min_length=1, description="Constraint expression (e.g. '{xor}', 'self.total >= 0')")
    target_ids: list[str] = Field(default_factory=list, description="Attached element IDs")


class SystemBoundaryNode(BaseNode):
    """Represents a System Boundary box on a Use Case Diagram enclosing use cases."""

    name: str = Field(default="System", min_length=1, description="Name/title of the system boundary")
    use_case_ids: list[str] = Field(default_factory=list, description="IDs of use cases inside this boundary")


# ---------------------------------------------------------
# 7. Activity Diagram Models
# ---------------------------------------------------------

ActivityNodeType = Literal[
    "Initial",
    "Action",
    "CallBehavior",
    "SendSignal",
    "AcceptEvent",
    "AcceptTimeEvent",
    "Decision",
    "Merge",
    "Fork",
    "Join",
    "ObjectNode",
    "DataStore",
    "CentralBuffer",
    "Final",
    "FlowFinal",
]


class ActivityNode(BaseNode):
    """Represents any UML 2.5 Activity Diagram node."""

    name: str = Field(..., min_length=1, description="Activity node name or action description")
    type: ActivityNodeType = Field(default="Action", description="UML 2.5 Activity node type")
    partition_id: Optional[str] = Field(default=None, description="Optional ID of enclosing swimlane / partition")


class ActivityPartitionNode(BaseNode):
    """Represents a swimlane / partition in an Activity Diagram for organizational grouping."""

    name: str = Field(..., min_length=1, description="Partition / Swimlane name (e.g. 'Customer', 'PaymentGateway')")
    activity_node_ids: list[str] = Field(default_factory=list, description="IDs of activity nodes assigned to this partition")
    orientation: Literal["vertical", "horizontal"] = Field(default="vertical", description="Swimlane orientation")


class ActivityFlow(RelationModel):
    """Represents a ControlFlow, ObjectFlow, or ExceptionHandler in an Activity Diagram."""

    type: str = Field(default="ControlFlow", description="Flow type: ControlFlow, ObjectFlow, or ExceptionHandler")
    guard: str = Field(default="", description="Guard condition expression, e.g. '[is_valid == true]'")
    weight: str = Field(default="", description="Optional edge weight")


# ---------------------------------------------------------
# 8. Deployment Diagram Models
# ---------------------------------------------------------

DeploymentNodeType = Literal[
    "Node",
    "Device",
    "ExecutionEnvironment",
    "DeploymentSpecification",
    "Component",
]


class DeployNode(BaseNode):
    """Represents a hardware, virtual machine, container, or deployment specification in a Deployment Diagram."""

    name: str = Field(..., min_length=1, description="Node or server name (e.g. 'App Server', 'PostgreSQL DB')")
    node_type: DeploymentNodeType = Field(default="Node", description="Node, Device, ExecutionEnvironment, DeploymentSpecification, or Component")
    parent_node_id: Optional[str] = Field(default=None, description="Optional parent node ID for nested environments")
    deployed_artifact_ids: list[str] = Field(default_factory=list, description="IDs of artifacts deployed on this node")
    deployment_location: str = Field(default="", description="Optional deploymentLocation for DeploymentSpecification")
    execution_location: str = Field(default="", description="Optional executionLocation for DeploymentSpecification")


class ArtifactNode(BaseNode):
    """Represents a software artifact (.jar, .war, docker image, binary, config file)."""

    name: str = Field(..., min_length=1, description="Artifact name (e.g. 'order-service.jar', 'schema.sql')")
    file_name: str = Field(default="", description="Optional physical file name")
    deployed_on_node_id: Optional[str] = Field(default=None, description="ID of node where this artifact is deployed")


DeploymentRelationType = Literal[
    "CommunicationPath",
    "Deployment",
    "Manifestation",
    "Dependency",
    "Association",
]


class DeploymentRelation(RelationModel):
    """Represents a communication path, deployment link, manifestation, or dependency in a Deployment Diagram."""

    type: str = Field(default="CommunicationPath", description="CommunicationPath, Deployment, Manifestation, Dependency, Association")
    protocol: str = Field(default="", description="Network protocol or port (e.g. 'HTTPS (Port 443)', 'TCP/IP (5432)')")


# ---------------------------------------------------------
# 9. Component Diagram Models
# ---------------------------------------------------------

ComponentElementType = Literal["Component", "Interface", "Package", "Artifact"]
ComponentRelationType = Literal["Dependency", "Usage", "Realization", "Association", "Assembly", "Delegation", "Manifestation"]


class ComponentNode(BaseNode):
    """Represents a software Component, Interface, Package, or Artifact in a UML Component Diagram."""

    name: str = Field(..., min_length=1, description="Component, Interface, Package, or Artifact name")
    component_type: ComponentElementType = Field(default="Component", description="Component, Interface, Package, or Artifact")
    stereotype: str = Field(default="", description="Optional stereotype (e.g. 'service', 'database', 'spa')")
    parent_component_id: Optional[str] = Field(default=None, description="Optional parent package/component ID for nesting")
    ports: list[str] = Field(default_factory=list, description="Optional port names exposed by this component")


class ComponentRelation(RelationModel):
    """Represents Dependency, Usage, Realization, Assembly, Delegation, Manifestation, or Association."""

    type: str = Field(default="Dependency", description="Dependency, Usage, Realization, Assembly, Delegation, Manifestation, Association")


# ---------------------------------------------------------
# 10. Sequence Diagram Models
# ---------------------------------------------------------

LifelineType = Literal["Lifeline", "Actor"]
MessageKind = Literal["Call", "Return", "Self", "Create", "Async", "Destroy", "Found", "Lost"]


class SequenceLifeline(BaseNode):
    """Represents a Lifeline or Actor participant in a UML Sequence Diagram."""

    name: str = Field(..., min_length=1, description="Participant name (e.g. 'Accountant', 'AuthController')")
    lifeline_type: LifelineType = Field(default="Lifeline", description="'Lifeline' or 'Actor'")


class SequenceMessage(BaseNode):
    """Represents a message exchanged between two lifelines in a Sequence Diagram."""

    source_id: str = Field(..., description="Sender lifeline ID")
    target_id: str = Field(..., description="Receiver lifeline ID")
    name: str = Field(default="", description="Message signature/label")
    kind: MessageKind = Field(default="Call", description="Call, Return, Self, Create, Async, Destroy, Found, or Lost")
    fragment_id: Optional[str] = Field(default=None, description="Optional CombinedFragment ID")
    operand_index: int = Field(default=0, description="Operand index inside CombinedFragment (0 for first branch, 1 for else)")


class SequenceOperand(BaseModel):
    """Represents a guarded operand branch inside a Combined Fragment (e.g. '[user != null]')."""

    guard: str = Field(default="", description="Guard expression (e.g. '[user != null]')")


class SequenceFragment(BaseNode):
    """Represents any of the 12 UML 2.5 Combined Fragments, InteractionUse (ref), or StateInvariant."""

    operator: str = Field(default="alt", description="alt, opt, loop, par, break, critical, neg, assert, strict, seq, ignore, consider, ref, invariant")
    operands: list[SequenceOperand] = Field(default_factory=list, description="Guarded operand branches")
    target_lifelines: list[str] = Field(default_factory=list, description="Optional covered lifeline names for ref/invariant")


# ---------------------------------------------------------
# 11. Additional UML 2.5 Diagrams & System Design (DFD)
# ---------------------------------------------------------

class ObjectInstanceNode(BaseNode):
    """Represents an InstanceSpecification on a UML Object Diagram (e.g. order1 : Order)."""

    name: str = Field(..., min_length=1, description="Instance name (e.g. 'order1')")
    classifier: str = Field(default="", description="Classifier / class name (e.g. 'Order')")
    slots: list[str] = Field(default_factory=list, description="Slot assignments (e.g. 'total = 1500')")
    package_id: Optional[str] = Field(default=None, description="Optional parent package ID")


class PackageDiagramNode(BaseNode):
    """Represents a Package, Model, or Subsystem on a UML Package Diagram."""

    name: str = Field(..., min_length=1, description="Package / Model / Subsystem name")
    kind: Literal["Package", "Model", "Subsystem"] = Field(default="Package", description="Package, Model, or Subsystem")
    parent_id: Optional[str] = Field(default=None, description="Optional parent container ID")


class CompositeNode(BaseNode):
    """Represents a StructuredClass, Part, Port, Collaboration, or CollaborationUse on a Composite Structure Diagram."""

    name: str = Field(..., min_length=1, description="Element name")
    kind: Literal["StructuredClass", "Part", "Port", "Collaboration", "CollaborationUse"] = Field(default="Part")
    classifier: str = Field(default="", description="Optional type/classifier name (e.g. 'engine : Engine')")
    multiplicity: str = Field(default="", description="Optional part multiplicity (e.g. '1..4')")
    parent_id: Optional[str] = Field(default=None, description="Optional enclosing StructuredClass or Collaboration ID")


class CommunicationParticipant(BaseNode):
    """Represents a Lifeline or Actor on a UML Communication Diagram."""

    name: str = Field(..., min_length=1, description="Participant name")
    kind: Literal["Lifeline", "Actor"] = Field(default="Lifeline")


class CommunicationMessageModel(BaseNode):
    """Represents a numbered message on a UML Communication Diagram (e.g. 1: login())."""

    source_id: str = Field(..., description="Sender participant ID")
    target_id: str = Field(..., description="Receiver participant ID")
    seq_no: str = Field(default="1", description="Sequence number (e.g. '1', '1.1', '2')")
    label: str = Field(default="", description="Message signature/text")


class InteractionOverviewNode(BaseNode):
    """Represents a control node or InteractionUse (ref) on a UML Interaction Overview Diagram."""

    name: str = Field(..., min_length=1, description="Node or InteractionUse reference name")
    kind: Literal["Initial", "Final", "FlowFinal", "Decision", "Merge", "Fork", "Join", "InteractionUse", "Interaction"] = Field(default="InteractionUse")


class TimingLifelineNode(BaseNode):
    """Represents a StateLifeline or ValueLifeline on a UML Timing Diagram."""

    name: str = Field(..., min_length=1, description="Lifeline name")
    kind: Literal["StateLifeline", "ValueLifeline"] = Field(default="StateLifeline")
    states: list[str] = Field(default_factory=list, description="Ordered state/value levels (bottom to top)")
    timeline: list[dict[str, Any]] = Field(default_factory=list, description="Sequence of {time, state, constraint} points")


class ProfileElementNode(BaseNode):
    """Represents a Profile, Stereotype, or Metaclass on a UML Profile Diagram."""

    name: str = Field(..., min_length=1, description="Profile, Stereotype, or Metaclass name")
    kind: Literal["Profile", "Stereotype", "Metaclass"] = Field(default="Stereotype")
    attributes: list[str] = Field(default_factory=list, description="Tagged value attributes on a Stereotype")
    parent_id: Optional[str] = Field(default=None, description="Optional parent Profile ID")


class DFDElementNode(BaseNode):
    """Represents an ExternalEntity, Process, or DataStore on a Data Flow Diagram (DFD)."""

    name: str = Field(..., min_length=1, description="Element name")
    kind: Literal["ExternalEntity", "Process", "DataStore"] = Field(default="Process")
    df_id: str = Field(default="", description="DFD identifier (e.g. '1.0', 'E1', '1' for D1)")
    location: str = Field(default="", description="Optional process location/service header")


# Backwards compatibility aliases
ClassRelation = RelationModel
ERRelation = RelationModel
UCRelation = RelationModel
TransitionModel = RelationModel
NoteModel = NoteNode
SystemBoundaryModel = SystemBoundaryNode
ActivityModel = ActivityNode
ActivityPartition = ActivityPartitionNode
DeploymentNode = DeployNode
ArtifactModel = ArtifactNode
DeploymentRelationModel = DeploymentRelation
ComponentModel = ComponentNode


