package com.mcp.visualparadigm;

import com.vp.plugin.ApplicationManager;
import com.vp.plugin.DiagramManager;
import com.vp.plugin.diagram.ICaptionUIModel;
import com.vp.plugin.diagram.IConnectorUIModel;
import com.vp.plugin.diagram.IDiagramElement;
import com.vp.plugin.diagram.IDiagramTypeConstants;
import com.vp.plugin.diagram.IDiagramUIModel;
import com.vp.plugin.diagram.IInteractionDiagramUIModel;
import com.vp.plugin.diagram.IShapeTypeConstants;
import com.vp.plugin.diagram.IShapeUIModel;
import com.vp.plugin.diagram.LayoutOption;
import com.vp.plugin.diagram.connector.IAssociationUIModel;
import com.vp.plugin.diagram.shape.IClassUIModel;
import com.vp.plugin.diagram.shape.IStructuredInterfaceUIModel;
import com.vp.plugin.diagram.shape.ISystemUIModel;
import com.vp.plugin.model.IActivation;
import com.vp.plugin.model.IActivity;
import com.vp.plugin.model.IActivityAction;
import com.vp.plugin.model.IActivityFinalNode;
import com.vp.plugin.model.IActivityPartition;
import com.vp.plugin.model.IActivitySwimlane2;
import com.vp.plugin.model.IActor;
import com.vp.plugin.model.IAnchor;
import com.vp.plugin.model.IArtifact;
import com.vp.plugin.model.IAssociation;
import com.vp.plugin.model.IAssociationEnd;
import com.vp.plugin.model.IAttribute;
import com.vp.plugin.model.IClass;
import com.vp.plugin.model.ICombinedFragment;
import com.vp.plugin.model.IComponent;
import com.vp.plugin.model.IConstraintElement;
import com.vp.plugin.model.IControlFlow;
import com.vp.plugin.model.IDBColumn;
import com.vp.plugin.model.IDBForeignKey;
import com.vp.plugin.model.IDBForeignKeyConstraint;
import com.vp.plugin.model.IDBTable;
import com.vp.plugin.model.IDecisionNode;
import com.vp.plugin.model.IDependency;
import com.vp.plugin.model.IDeployment;
import com.vp.plugin.model.IExtend;
import com.vp.plugin.model.IExtensionPoint;
import com.vp.plugin.model.IFinalState2;
import com.vp.plugin.model.IFlowFinalNode;
import com.vp.plugin.model.IForkNode;
import com.vp.plugin.model.IGeneralization;
import com.vp.plugin.model.IInclude;
import com.vp.plugin.model.IInitialNode;
import com.vp.plugin.model.IInitialPseudoState;
import com.vp.plugin.model.IInteractionActor;
import com.vp.plugin.model.IInteractionConstraint;
import com.vp.plugin.model.IInteractionLifeLine;
import com.vp.plugin.model.IInteractionOperand;
import com.vp.plugin.model.IInterface;
import com.vp.plugin.model.IJoinNode;
import com.vp.plugin.model.IMergeNode;
import com.vp.plugin.model.IMessage;
import com.vp.plugin.model.IModelElement;
import com.vp.plugin.model.INOTE;
import com.vp.plugin.model.INode;
import com.vp.plugin.model.IObjectFlow;
import com.vp.plugin.model.IOperation;
import com.vp.plugin.model.IPackage;
import com.vp.plugin.model.IParameter;
import com.vp.plugin.model.IPort;
import com.vp.plugin.model.IProject;
import com.vp.plugin.model.IRealization;
import com.vp.plugin.model.IRelationshipEnd;
import com.vp.plugin.model.IState2;
import com.vp.plugin.model.ISystem;
import com.vp.plugin.model.ITransition2;
import com.vp.plugin.model.IUsage;
import com.vp.plugin.model.IUseCase;
import com.vp.plugin.model.factory.IModelElementFactory;

import java.awt.Color;
import java.awt.Point;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Native Visual Paradigm OpenAPI diagram renderer and layout controller.
 * Builds UML and ERD models directly via IModelElementFactory and DiagramManager
 * without intermediate XMI files, then applies Visual Paradigm's built-in
 * fitSize, orthogonal edge routing, and auto-layout engines.
 */
public final class NativeDiagramRenderer {

    private NativeDiagramRenderer() {}

    /**
     * Render one or more diagrams described in the JSON payload directly in VP.
     * Must be called on the Swing Event Dispatch Thread (EDT).
     */
    public static Map<String, Object> renderPayload(Map<String, Object> payload) {
        Map<String, Object> response = new LinkedHashMap<String, Object>();
        List<Map<String, Object>> createdDiagrams = new ArrayList<Map<String, Object>>();

        ApplicationManager app = ApplicationManager.instance();
        if (app == null || app.getDiagramManager() == null) {
            response.put("success", Boolean.FALSE);
            response.put("error", "Visual Paradigm DiagramManager is unavailable.");
            return response;
        }

        DiagramManager dm = app.getDiagramManager();
        IProject project = (app.getProjectManager() != null) ? app.getProjectManager().getProject() : null;
        if (project == null) {
            response.put("success", Boolean.FALSE);
            response.put("error", "No active Visual Paradigm project. Please open or create a project first.");
            return response;
        }

        boolean replaceExisting = SimpleJson.bool(payload, "replace", true);
        boolean defaultPreserveLayout = SimpleJson.bool(payload, "preserve_layout", true);
        String defaultLayout = SimpleJson.str(payload, "layout", "auto");
        String defaultConnStyle = SimpleJson.str(payload, "connector_style", "rectilinear");

        List<Map<String, Object>> diagrams = SimpleJson.listOfMaps(payload, "diagrams");
        if (diagrams.isEmpty() && payload.containsKey("type")) {
            diagrams = new ArrayList<Map<String, Object>>();
            diagrams.add(payload);
        }

        IDiagramUIModel lastOpened = null;
        for (Map<String, Object> dSpec : diagrams) {
            String dType = SimpleJson.str(dSpec, "type", "ClassDiagram");
            String dName = SimpleJson.str(dSpec, "name", dType);
            String layoutMode = SimpleJson.str(dSpec, "layout", defaultLayout);
            String connStyle = SimpleJson.str(dSpec, "connector_style", defaultConnStyle);
            boolean replace = SimpleJson.bool(dSpec, "replace", replaceExisting);
            boolean preserveLayout = SimpleJson.bool(dSpec, "preserve_layout", defaultPreserveLayout);

            List<String> diagWarnings = new ArrayList<String>();
            IDiagramUIModel diag = renderSingleDiagram(dm, project, dType, dName, dSpec, replace, preserveLayout, layoutMode, connStyle, diagWarnings);
            if (diag != null) {
                lastOpened = diag;
                Map<String, Object> info = new LinkedHashMap<String, Object>();
                info.put("name", diag.getName());
                info.put("type", dType);
                IDiagramElement[] elems = diag.toDiagramElementArray();
                info.put("elements", elems != null ? elems.length : 0);
                info.put("audit", auditDiagramGeometry(diag));
                if (!diagWarnings.isEmpty()) {
                    info.put("warnings", diagWarnings);
                }
                createdDiagrams.add(info);
            }
        }

        if (lastOpened != null) {
            try {
                dm.openDiagram(lastOpened);
            } catch (Throwable ignored) {}
        }

        response.put("success", Boolean.TRUE);
        response.put("diagrams", createdDiagrams);
        response.put("message", "Rendered " + createdDiagrams.size() + " diagram(s) natively via Visual Paradigm OpenAPI.");
        return response;
    }

    /**
     * Re-layout an existing or active diagram on demand.
     */
    public static Map<String, Object> applyLayoutRequest(Map<String, Object> payload) {
        Map<String, Object> response = new LinkedHashMap<String, Object>();
        ApplicationManager app = ApplicationManager.instance();
        if (app == null || app.getDiagramManager() == null) {
            response.put("success", Boolean.FALSE);
            response.put("error", "DiagramManager unavailable.");
            return response;
        }

        DiagramManager dm = app.getDiagramManager();
        String diagramName = SimpleJson.str(payload, "diagram", "");
        String layoutMode = SimpleJson.str(payload, "layout", "auto");
        String connectorStyle = SimpleJson.str(payload, "connector_style", "rectilinear");

        IDiagramUIModel target = findDiagram(app, diagramName);
        if (target == null) {
            response.put("success", Boolean.FALSE);
            response.put("error", "No matching or active diagram found.");
            return response;
        }

        int vpConnStyle = resolveConnectorStyle(connectorStyle);
        applyConnectorStyleToDiagram(target, vpConnStyle);
        applyNativeLayout(dm, target, target.getType(), layoutMode, connectorStyle, false);

        response.put("success", Boolean.TRUE);
        response.put("diagram", target.getName());
        response.put("layout", layoutMode);
        response.put("connector_style", connectorStyle);
        response.put("audit", auditDiagramGeometry(target));
        return response;
    }

    /**
     * Inspect currently open Visual Paradigm project with deep model metadata
     * (columns, attributes, methods, connectors, bounds) and geometry audit.
     */
    public static Map<String, Object> inspectProject(String filterDiagramName) {
        return inspectProject(filterDiagramName, false);
    }

    public static Map<String, Object> inspectProject(String filterDiagramName, boolean includeStyles) {
        Map<String, Object> response = new LinkedHashMap<String, Object>();
        ApplicationManager app = ApplicationManager.instance();
        if (app == null || app.getProjectManager() == null || app.getProjectManager().getProject() == null) {
            response.put("success", Boolean.FALSE);
            response.put("error", "No active Visual Paradigm project.");
            return response;
        }

        IProject project = app.getProjectManager().getProject();
        response.put("success", Boolean.TRUE);
        response.put("project", project.getName() != null ? project.getName() : "Untitled");

        List<Map<String, Object>> diagList = new ArrayList<Map<String, Object>>();
        IDiagramUIModel[] allDiagrams = project.toDiagramArray();
        if (allDiagrams != null) {
            for (IDiagramUIModel d : allDiagrams) {
                if (filterDiagramName != null && !filterDiagramName.trim().isEmpty()
                        && !filterDiagramName.trim().equalsIgnoreCase(d.getName())) {
                    continue;
                }
                Map<String, Object> dInfo = new LinkedHashMap<String, Object>();
                dInfo.put("name", d.getName());
                dInfo.put("type", d.getType());

                List<Map<String, Object>> shapes = new ArrayList<Map<String, Object>>();
                List<Map<String, Object>> connectors = new ArrayList<Map<String, Object>>();
                IDiagramElement[] elems = d.toDiagramElementArray();
                if (elems != null) {
                    for (IDiagramElement el : elems) {
                        if (el instanceof IConnectorUIModel) {
                            IConnectorUIModel conn = (IConnectorUIModel) el;
                            IModelElement me = conn.getMetaModelElement();
                            IDiagramElement fromEl = conn.getFromShape();
                            IDiagramElement toEl = conn.getToShape();
                            String fromName = (fromEl != null && fromEl.getMetaModelElement() != null && fromEl.getMetaModelElement().getName() != null)
                                    ? fromEl.getMetaModelElement().getName() : "";
                            String toName = (toEl != null && toEl.getMetaModelElement() != null && toEl.getMetaModelElement().getName() != null)
                                    ? toEl.getMetaModelElement().getName() : "";
                            Map<String, Object> cInfo = new LinkedHashMap<String, Object>();
                            cInfo.put("type", conn.getShapeType() != null ? conn.getShapeType() : "Connector");
                            cInfo.put("from", fromName);
                            cInfo.put("to", toName);
                            cInfo.put("name", (me != null && me.getName() != null) ? me.getName() : "");
                            if (me != null) {
                                UniversalModelEngine.readModelMetadata(me, cInfo);
                            }
                            if (includeStyles) {
                                Map<String, Object> cStyle = StyleEngine.readElementStyle(conn);
                                if (!cStyle.isEmpty()) cInfo.put("style", cStyle);
                            }
                            connectors.add(cInfo);
                        } else if (el instanceof IShapeUIModel) {
                            IShapeUIModel sh = (IShapeUIModel) el;
                            IModelElement me = sh.getMetaModelElement();
                            Map<String, Object> sInfo = new LinkedHashMap<String, Object>();
                            sInfo.put("type", sh.getShapeType());
                            sInfo.put("name", (me != null && me.getName() != null) ? me.getName() : "");
                            sInfo.put("x", Integer.valueOf(sh.getX()));
                            sInfo.put("y", Integer.valueOf(sh.getY()));
                            sInfo.put("w", Integer.valueOf(sh.getWidth()));
                            sInfo.put("h", Integer.valueOf(sh.getHeight()));

                            IDiagramElement par = sh.getParent();
                            if (par != null && par.getMetaModelElement() != null && par.getMetaModelElement().getName() != null) {
                                sInfo.put("parent", par.getMetaModelElement().getName());
                            }

                            // Deep inspection for ERD tables
                            if (me instanceof IDBTable) {
                                IDBTable tbl = (IDBTable) me;
                                List<Map<String, Object>> colsOut = new ArrayList<Map<String, Object>>();
                                IDBColumn[] cols = tbl.toDBColumnArray();
                                if (cols != null) {
                                    for (IDBColumn col : cols) {
                                        Map<String, Object> cMap = new LinkedHashMap<String, Object>();
                                        cMap.put("name", col.getName() != null ? col.getName() : "");
                                        String tText = "";
                                        try { tText = col.getTypeInText(); } catch (Throwable ignored) {}
                                        if (tText == null || tText.isEmpty()) {
                                            tText = col.getTypeName() != null ? col.getTypeName() : "";
                                        }
                                        cMap.put("type", tText);
                                        cMap.put("is_pk", Boolean.valueOf(col.isPrimaryKey()));
                                        cMap.put("is_fk", Boolean.valueOf(col.foreignKeyConstraintCount() > 0));
                                        cMap.put("is_unique", Boolean.valueOf(col.isUnique()));
                                        cMap.put("is_nullable", Boolean.valueOf(col.isNullable()));
                                        colsOut.add(cMap);
                                    }
                                }
                                sInfo.put("columns", colsOut);
                            }

                            // Deep inspection for UML classes/interfaces
                            if (me instanceof IClass) {
                                IClass cls = (IClass) me;
                                sInfo.put("is_abstract", Boolean.valueOf(cls.isAbstract()));
                                List<Map<String, Object>> attrsOut = new ArrayList<Map<String, Object>>();
                                IAttribute[] attrs = cls.toAttributeArray();
                                if (attrs != null) {
                                    for (IAttribute a : attrs) {
                                        Map<String, Object> aMap = new LinkedHashMap<String, Object>();
                                        aMap.put("name", a.getName() != null ? a.getName() : "");
                                        aMap.put("type", a.getTypeAsString() != null ? a.getTypeAsString() : "");
                                        aMap.put("visibility", a.getVisibility() != null ? a.getVisibility() : "public");
                                        attrsOut.add(aMap);
                                    }
                                }
                                sInfo.put("attributes", attrsOut);

                                List<Map<String, Object>> opsOut = new ArrayList<Map<String, Object>>();
                                IOperation[] ops = cls.toOperationArray();
                                if (ops != null) {
                                    for (IOperation op : ops) {
                                        Map<String, Object> oMap = new LinkedHashMap<String, Object>();
                                        oMap.put("name", op.getName() != null ? op.getName() : "");
                                        oMap.put("return_type", op.getReturnTypeAsString() != null ? op.getReturnTypeAsString() : "void");
                                        opsOut.add(oMap);
                                    }
                                }
                                sInfo.put("methods", opsOut);
                            }

                            if (me != null) {
                                UniversalModelEngine.readModelMetadata(me, sInfo);
                            }
                            if (includeStyles) {
                                Map<String, Object> sStyle = StyleEngine.readElementStyle(sh);
                                if (!sStyle.isEmpty()) sInfo.put("style", sStyle);
                            }

                            shapes.add(sInfo);
                        }
                    }
                }
                dInfo.put("shape_count", shapes.size());
                dInfo.put("connector_count", connectors.size());
                dInfo.put("shapes", shapes);
                dInfo.put("connectors", connectors);
                dInfo.put("audit", auditDiagramGeometry(d));
                diagList.add(dInfo);
            }
        }
        response.put("diagrams", diagList);
        return response;
    }

    /**
     * Fast structural geometry audit (like Playwright accessibility snapshot):
     * detects sibling overlaps and children escaping parent containers without requiring PNG vision tokens.
     */
    private static Map<String, Object> auditDiagramGeometry(IDiagramUIModel diagram) {
        Map<String, Object> audit = new LinkedHashMap<String, Object>();
        List<IShapeUIModel> shapes = new ArrayList<IShapeUIModel>();
        IDiagramElement[] elems = (diagram != null) ? diagram.toDiagramElementArray() : null;
        int minX = Integer.MAX_VALUE, minY = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE, maxY = Integer.MIN_VALUE;

        if (elems != null) {
            for (IDiagramElement el : elems) {
                if (el instanceof IShapeUIModel) {
                    IShapeUIModel s = (IShapeUIModel) el;
                    if (s.getWidth() > 0 && s.getHeight() > 0) {
                        shapes.add(s);
                        minX = Math.min(minX, s.getX());
                        minY = Math.min(minY, s.getY());
                        maxX = Math.max(maxX, s.getX() + s.getWidth());
                        maxY = Math.max(maxY, s.getY() + s.getHeight());
                    }
                }
            }
        }

        List<String> overlapPairs = new ArrayList<String>();
        List<String> escapedChildren = new ArrayList<String>();
        java.util.Set<IDiagramElement> containers = new java.util.HashSet<IDiagramElement>();
        for (IShapeUIModel s : shapes) {
            if (s.getParent() != null) {
                containers.add(s.getParent());
            }
        }

        for (int i = 0; i < shapes.size(); i++) {
            IShapeUIModel a = shapes.get(i);
            IDiagramElement pa = a.getParent();
            // Check if child escapes its parent container
            if (pa instanceof IShapeUIModel) {
                IShapeUIModel p = (IShapeUIModel) pa;
                int tol = 8;
                if (a.getX() < p.getX() - tol || a.getY() < p.getY() - tol
                        || (a.getX() + a.getWidth()) > (p.getX() + p.getWidth() + tol)
                        || (a.getY() + a.getHeight()) > (p.getY() + p.getHeight() + tol)) {
                    String an = shapeDisplayName(a);
                    if (!an.isEmpty() && escapedChildren.size() < 8) {
                        escapedChildren.add(an);
                    }
                }
            }
            // Check sibling overlaps (same parent, neither is an ancestor of the other)
            for (int j = i + 1; j < shapes.size(); j++) {
                IShapeUIModel b = shapes.get(j);
                if (pa != b.getParent()) continue;
                int ox = Math.min(a.getX() + a.getWidth(), b.getX() + b.getWidth()) - Math.max(a.getX(), b.getX());
                int oy = Math.min(a.getY() + a.getHeight(), b.getY() + b.getHeight()) - Math.max(a.getY(), b.getY());
                if (ox > 4 && oy > 4) {
                    if (overlapPairs.size() < 8) {
                        overlapPairs.add(shapeDisplayName(a) + " <-> " + shapeDisplayName(b));
                    }
                }
            }
        }

        int totalW = (maxX > minX) ? (maxX - minX) : 0;
        int totalH = (maxY > minY) ? (maxY - minY) : 0;
        audit.put("overlaps", Integer.valueOf(overlapPairs.size()));
        if (!overlapPairs.isEmpty()) audit.put("overlap_pairs", overlapPairs);
        audit.put("out_of_parent", Integer.valueOf(escapedChildren.size()));
        if (!escapedChildren.isEmpty()) audit.put("out_of_parent_names", escapedChildren);
        audit.put("bounds", totalW + "x" + totalH);
        audit.put("ok", Boolean.valueOf(overlapPairs.isEmpty() && escapedChildren.isEmpty()));
        return audit;
    }

    private static String shapeDisplayName(IShapeUIModel s) {
        if (s == null) return "";
        IModelElement m = s.getMetaModelElement();
        if (m != null && m.getName() != null && !m.getName().trim().isEmpty()) {
            return m.getName().trim();
        }
        return s.getShapeType() != null ? s.getShapeType() : "Shape";
    }

    private static IDiagramUIModel findDiagram(ApplicationManager app, String name) {
        if (name != null && !name.trim().isEmpty() && app.getProjectManager() != null && app.getProjectManager().getProject() != null) {
            IDiagramUIModel[] all = app.getProjectManager().getProject().toDiagramArray();
            if (all != null) {
                for (IDiagramUIModel d : all) {
                    if (name.trim().equalsIgnoreCase(d.getName())) {
                        return d;
                    }
                }
            }
        }
        if (app.getDiagramManager() != null) {
            IDiagramUIModel active = app.getDiagramManager().getActiveDiagram();
            if (active != null) return active;
            IDiagramUIModel[] opened = app.getDiagramManager().getOpenedDiagrams();
            if (opened != null && opened.length > 0) return opened[0];
        }
        if (app.getProjectManager() != null && app.getProjectManager().getProject() != null) {
            IDiagramUIModel[] all = app.getProjectManager().getProject().toDiagramArray();
            if (all != null && all.length > 0) return all[all.length - 1];
        }
        return null;
    }

    private static IDiagramUIModel renderSingleDiagram(
            DiagramManager dm,
            IProject project,
            String dType,
            String dName,
            Map<String, Object> spec,
            boolean replace,
            boolean preserveLayout,
            String layoutMode,
            String connStyleName,
            List<String> warnings
    ) {
        Map<String, int[]> savedBounds = new LinkedHashMap<String, int[]>();
        Map<String, Point[]> savedConnPoints = new LinkedHashMap<String, Point[]>();
        Map<String, Integer> savedConnStyles = new LinkedHashMap<String, Integer>();

        if (replace && dName != null && !dName.trim().isEmpty()) {
            if (preserveLayout && !"SequenceDiagram".equalsIgnoreCase(dType)) {
                snapshotDiagramLayout(project, dName, savedBounds, savedConnPoints, savedConnStyles);
            }
            deleteExistingDiagramByName(project, dName);
        }

        String vpDiagType = resolveDiagramType(dType);
        IDiagramUIModel diagram = dm.createDiagram(vpDiagType);
        if (diagram == null) {
            throw new IllegalStateException("Visual Paradigm returned null for diagram type: " + vpDiagType);
        }
        diagram.setName(dName);

        int vpConnStyle = resolveConnectorStyle(connStyleName);
        try {
            diagram.setConnectorStyle(vpConnStyle);
        } catch (Throwable ignored) {}

        Map<String, IModelElement> modelById = new LinkedHashMap<String, IModelElement>();
        Map<String, IShapeUIModel> shapeById = new LinkedHashMap<String, IShapeUIModel>();
        Map<String, String> parentById = new LinkedHashMap<String, String>();
        boolean hasContainerNesting = false;

        if ("ClassDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = renderClassDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle);
        } else if ("ERDiagram".equalsIgnoreCase(dType)) {
            renderERDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle);
        } else if ("UseCaseDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = renderUseCaseDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle);
        } else if ("StateDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = renderStateDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle);
        } else if ("ActivityDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = renderActivityDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle);
        } else if ("DeploymentDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = renderDeploymentDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle);
        } else if ("ComponentDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = renderComponentDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle);
        } else if ("SequenceDiagram".equalsIgnoreCase(dType) || "InteractionDiagram".equalsIgnoreCase(dType)) {
            renderSequenceDiagram(dm, diagram, spec);
            hasContainerNesting = true; // Sequence diagrams manage their own vertical timeline layout
        } else if ("ObjectDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = SystemDesignRenderer.renderObjectDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle, warnings);
        } else if ("PackageDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = SystemDesignRenderer.renderPackageDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle, warnings);
        } else if ("CompositeStructureDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = SystemDesignRenderer.renderCompositeStructureDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle, warnings);
        } else if ("CommunicationDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = SystemDesignRenderer.renderCommunicationDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle, warnings);
        } else if ("InteractionOverviewDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = SystemDesignRenderer.renderInteractionOverviewDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle, warnings);
        } else if ("TimingDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = SystemDesignRenderer.renderTimingDiagram(dm, diagram, spec, modelById, shapeById, warnings);
        } else if ("ProfileDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = SystemDesignRenderer.renderProfileDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle, warnings);
        } else if ("DataFlowDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = SystemDesignRenderer.renderDataFlowDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle, warnings);
        } else if ("BusinessProcessDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = BusinessDesignRenderer.renderBpmnDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle, warnings);
        } else if ("ArchiMateDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = BusinessDesignRenderer.renderArchiMateDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle, warnings);
        } else if ("EPCDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = BusinessDesignRenderer.renderEpcDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle, warnings);
        } else if ("ProcessMapDiagram".equalsIgnoreCase(dType) || "PMProcessMap".equalsIgnoreCase(dType)) {
            hasContainerNesting = BusinessDesignRenderer.renderProcessMapDiagram(dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle, warnings);
        } else if ("OrganizationChart".equalsIgnoreCase(dType)) {
            hasContainerNesting = BusinessDesignRenderer.renderOrgChartDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle, warnings);
        } else if ("DecisionModelDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = BusinessDesignRenderer.renderDecisionModelDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle, warnings);
        } else if ("DTBDecisionTableEditorDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = BusinessDesignRenderer.renderDecisionTableDiagram(dm, diagram, spec, modelById, shapeById, warnings);
        } else if ("BusinessMotivationModelDiagram".equalsIgnoreCase(dType)) {
            hasContainerNesting = BusinessDesignRenderer.renderBmmDiagram(dm, diagram, spec, modelById, shapeById, vpConnStyle, warnings);
        }

        // Render universal raw VP elements/connectors (any of the 1,318 openapi.jar types)
        UniversalModelEngine.renderRawElementsAndConnectors(
                dm, diagram, spec, modelById, shapeById, parentById, vpConnStyle, warnings
        );

        // Render universal Notes, Constraints, and Anchor links
        renderNotes(dm, diagram, spec, modelById, shapeById);
        SystemDesignRenderer.renderConstraints(dm, diagram, spec, modelById, shapeById);

        // Apply universal 1-to-1 styles, stereotypes, tagged values, and vp_properties
        applyUniversalSpecMetadata(diagram, spec, modelById, shapeById, warnings);

        // Open diagram first so VP layout & font metrics engine is fully initialized
        dm.openDiagram(diagram);

        int restored = 0;
        if (preserveLayout && !savedBounds.isEmpty()) {
            restored = restoreDiagramLayout(diagram, savedBounds, savedConnPoints, savedConnStyles);
        }

        if (restored == 0) {
            applyNativeLayout(dm, diagram, dType, layoutMode, connStyleName, hasContainerNesting);
        }

        if (!parentById.isEmpty()) {
            fixContainerZOrder(shapeById, parentById);
        }

        return diagram;
    }

    @SuppressWarnings("unchecked")
    private static void applyUniversalSpecMetadata(
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            List<String> warnings
    ) {
        if (spec == null) return;

        Map<String, Object> diagStyle = SimpleJson.map(spec, "diagram_style");
        if (diagStyle == null) diagStyle = SimpleJson.map(spec, "style");
        if (diagStyle != null && !diagStyle.isEmpty()) {
            StyleEngine.applyDiagramStyle(diagram, diagStyle, warnings);
        }

        String[] itemLists = new String[] {
                "packages", "classes", "entities", "views", "procedures", "sequences",
                "actors", "use_cases", "states", "partitions", "nodes", "artifacts",
                "components", "interfaces", "ports", "objects", "participants", "lifelines", "notes",
                "pools", "lanes", "elements", "units", "processes", "decisions", "rule_families", "rules"
        };
        for (String listKey : itemLists) {
            List<Map<String, Object>> items = SimpleJson.listOfMaps(spec, listKey);
            for (Map<String, Object> item : items) {
                boolean hasMeta = item.containsKey("stereotypes") || item.containsKey("stereotype")
                        || item.containsKey("tagged_values") || item.containsKey("vp_properties")
                        || item.containsKey("html_documentation");
                Map<String, Object> itemStyle = SimpleJson.map(item, "style");
                if (!hasMeta && (itemStyle == null || itemStyle.isEmpty())) {
                    continue;
                }
                String id = SimpleJson.str(item, "id", SimpleJson.str(item, "name", ""));
                if (id.isEmpty()) continue;

                IModelElement model = modelById.get(id);
                if (model != null && hasMeta) {
                    UniversalModelEngine.applyMetadataAndProperties(model, item, warnings);
                }
                IShapeUIModel shape = shapeById.get(id);
                if (shape != null && itemStyle != null && !itemStyle.isEmpty()) {
                    StyleEngine.applyElementStyle(shape, itemStyle, warnings);
                }
            }
        }

        // Optional diagram-level element_styles map: { "EntityNameOrId": { "fill": "#...", ... } }
        Map<String, Object> elemStyles = SimpleJson.map(spec, "element_styles");
        if (elemStyles != null && !elemStyles.isEmpty()) {
            IDiagramElement[] allElems = diagram.toDiagramElementArray();
            for (Map.Entry<String, Object> entry : elemStyles.entrySet()) {
                if (!(entry.getValue() instanceof Map)) continue;
                String targetKey = entry.getKey();
                Map<String, Object> stMap = (Map<String, Object>) entry.getValue();
                IShapeUIModel sh = shapeById.get(targetKey);
                if (sh != null) {
                    StyleEngine.applyElementStyle(sh, stMap, warnings);
                    continue;
                }
                if (allElems != null) {
                    for (IDiagramElement el : allElems) {
                        IModelElement me = el.getMetaModelElement();
                        if (me != null && me.getName() != null && targetKey.equalsIgnoreCase(me.getName().trim())) {
                            StyleEngine.applyElementStyle(el, stMap, warnings);
                        }
                    }
                }
            }
        }
    }

    private static String shapeLayoutKey(IShapeUIModel shape) {
        IModelElement me = shape.getMetaModelElement();
        String name = (me != null && me.getName() != null) ? me.getName().trim().toLowerCase() : "";
        if (name.isEmpty()) return "";
        String stype = (shape.getShapeType() != null) ? shape.getShapeType().trim().toLowerCase() : "";
        return stype + ":" + name;
    }

    private static String shapeNameKey(IShapeUIModel shape) {
        IModelElement me = shape.getMetaModelElement();
        return (me != null && me.getName() != null) ? me.getName().trim().toLowerCase() : "";
    }

    private static String connectorLayoutKey(IConnectorUIModel conn, boolean includeType) {
        IShapeUIModel fs = conn.getFromShape();
        IShapeUIModel ts = conn.getToShape();
        if (fs == null || ts == null) return "";
        String fn = shapeNameKey(fs);
        String tn = shapeNameKey(ts);
        if (fn.isEmpty() || tn.isEmpty()) return "";
        if (!includeType) return fn + "->" + tn;
        String ct = (conn.getShapeType() != null) ? conn.getShapeType().trim().toLowerCase() : "";
        return fn + "->" + tn + ":" + ct;
    }

    private static void snapshotDiagramLayout(
            IProject project,
            String dName,
            Map<String, int[]> savedBounds,
            Map<String, Point[]> savedConnPoints,
            Map<String, Integer> savedConnStyles
    ) {
        try {
            IDiagramUIModel[] existing = project.toDiagramArray();
            if (existing == null) return;
            for (IDiagramUIModel d : existing) {
                if (d == null || !dName.equalsIgnoreCase(d.getName())) continue;
                IDiagramElement[] elems = d.toDiagramElementArray();
                if (elems == null) continue;
                for (IDiagramElement el : elems) {
                    if (el instanceof IShapeUIModel) {
                        IShapeUIModel s = (IShapeUIModel) el;
                        if (s.getWidth() <= 0 || s.getHeight() <= 0) continue;
                        int[] b = new int[] { s.getX(), s.getY(), s.getWidth(), s.getHeight() };
                        String key = shapeLayoutKey(s);
                        String fallback = shapeNameKey(s);
                        if (!key.isEmpty()) savedBounds.put(key, b);
                        if (!fallback.isEmpty() && !savedBounds.containsKey(fallback)) {
                            savedBounds.put(fallback, b);
                        }
                    } else if (el instanceof IConnectorUIModel) {
                        IConnectorUIModel c = (IConnectorUIModel) el;
                        Point[] pts = c.getPoints();
                        if (pts != null && pts.length >= 2) {
                            Point[] copy = new Point[pts.length];
                            for (int i = 0; i < pts.length; i++) {
                                copy[i] = new Point(pts[i].x, pts[i].y);
                            }
                            String key = connectorLayoutKey(c, true);
                            String fallback = connectorLayoutKey(c, false);
                            int style = c.getConnectorStyle();
                            if (!key.isEmpty()) {
                                savedConnPoints.put(key, copy);
                                savedConnStyles.put(key, Integer.valueOf(style));
                            }
                            if (!fallback.isEmpty() && !savedConnPoints.containsKey(fallback)) {
                                savedConnPoints.put(fallback, copy);
                                savedConnStyles.put(fallback, Integer.valueOf(style));
                            }
                        }
                    }
                }
            }
        } catch (Throwable ignored) {}
    }

    private static int restoreDiagramLayout(
            IDiagramUIModel diagram,
            Map<String, int[]> savedBounds,
            Map<String, Point[]> savedConnPoints,
            Map<String, Integer> savedConnStyles
    ) {
        int restoredShapes = 0;
        java.util.Set<IShapeUIModel> restoredSet = new java.util.HashSet<IShapeUIModel>();
        List<IShapeUIModel> unRestoredTopShapes = new ArrayList<IShapeUIModel>();
        IDiagramElement[] elems = diagram.toDiagramElementArray();
        if (elems == null) return 0;

        int maxRestoredRight = 60;
        int minRestoredTop = Integer.MAX_VALUE;

        for (IDiagramElement el : elems) {
            if (!(el instanceof IShapeUIModel)) continue;
            IShapeUIModel s = (IShapeUIModel) el;
            int[] b = savedBounds.get(shapeLayoutKey(s));
            if (b == null) b = savedBounds.get(shapeNameKey(s));
            if (b != null) {
                int w = (s instanceof IStructuredInterfaceUIModel) ? b[2] : Math.max(b[2], s.getWidth());
                int h = (s instanceof IStructuredInterfaceUIModel) ? b[3] : Math.max(b[3], s.getHeight());
                s.setBounds(b[0], b[1], w, h);
                restoredSet.add(s);
                restoredShapes++;
                if (b[0] + w > maxRestoredRight) maxRestoredRight = b[0] + w;
                if (b[1] < minRestoredTop) minRestoredTop = b[1];
            } else if (s.getParent() == null) {
                unRestoredTopShapes.add(s);
            }
        }

        // Shift newly added shapes clear of restored bounds so they never overlap manually placed shapes
        if (restoredShapes > 0 && !unRestoredTopShapes.isEmpty()) {
            int nextX = maxRestoredRight + 80;
            int nextY = (minRestoredTop < Integer.MAX_VALUE) ? minRestoredTop : 60;
            for (IShapeUIModel ns : unRestoredTopShapes) {
                boolean collides = false;
                for (IShapeUIModel rs : restoredSet) {
                    if (rs.getParent() != null) continue;
                    int ox = Math.min(ns.getX() + ns.getWidth(), rs.getX() + rs.getWidth()) - Math.max(ns.getX(), rs.getX());
                    int oy = Math.min(ns.getY() + ns.getHeight(), rs.getY() + rs.getHeight()) - Math.max(ns.getY(), rs.getY());
                    if (ox > -12 && oy > -12) {
                        collides = true;
                        break;
                    }
                }
                if (collides) {
                    ns.setBounds(nextX, nextY, ns.getWidth(), ns.getHeight());
                    nextY += ns.getHeight() + 50;
                }
            }
        }

        for (IDiagramElement el : elems) {
            if (!(el instanceof IConnectorUIModel)) continue;
            IConnectorUIModel c = (IConnectorUIModel) el;
            IShapeUIModel fs = c.getFromShape();
            IShapeUIModel ts = c.getToShape();
            if (fs == null || ts == null || !restoredSet.contains(fs) || !restoredSet.contains(ts)) continue;
            String key = connectorLayoutKey(c, true);
            Point[] pts = savedConnPoints.get(key);
            Integer style = savedConnStyles.get(key);
            if (pts == null) {
                String fb = connectorLayoutKey(c, false);
                pts = savedConnPoints.get(fb);
                style = savedConnStyles.get(fb);
            }
            if (pts != null && pts.length >= 2) {
                try {
                    if (style != null) c.setConnectorStyle(style.intValue());
                    c.clearPoints();
                    for (Point p : pts) {
                        c.addPoint(new Point(p.x, p.y));
                    }
                } catch (Throwable ignored) {}
            }
        }
        return restoredShapes;
    }

    private static void deleteExistingDiagramByName(IProject project, String dName) {
        try {
            IDiagramUIModel[] existing = project.toDiagramArray();
            if (existing == null) return;
            List<IModelElement> candidateModels = new ArrayList<IModelElement>();
            for (IDiagramUIModel d : existing) {
                if (d != null && dName.equalsIgnoreCase(d.getName())) {
                    try {
                        IDiagramElement[] elems = d.toDiagramElementArray();
                        if (elems != null) {
                            for (IDiagramElement el : elems) {
                                IModelElement me = el.getMetaModelElement();
                                if (me != null && !candidateModels.contains(me)) {
                                    candidateModels.add(me);
                                }
                            }
                        }
                    } catch (Throwable ignored) {}
                    d.delete();
                }
            }
            // Clean up unreferenced orphan model elements left behind by deleted diagram views
            for (IModelElement me : candidateModels) {
                try {
                    IDiagramElement[] views = me.getDiagramElements();
                    if (views == null || views.length == 0) {
                        me.delete();
                    }
                } catch (Throwable ignored) {}
            }
        } catch (Throwable ignored) {}
    }

    private static String resolveDiagramType(String dType) {
        if (dType == null || dType.trim().isEmpty()) return IDiagramTypeConstants.DIAGRAM_TYPE_CLASS_DIAGRAM;
        if ("ERDiagram".equalsIgnoreCase(dType)) return IDiagramTypeConstants.DIAGRAM_TYPE_ER_DIAGRAM;
        if ("UseCaseDiagram".equalsIgnoreCase(dType)) return IDiagramTypeConstants.DIAGRAM_TYPE_USE_CASE_DIAGRAM;
        if ("StateDiagram".equalsIgnoreCase(dType)) return IDiagramTypeConstants.DIAGRAM_TYPE_STATE_DIAGRAM;
        if ("ActivityDiagram".equalsIgnoreCase(dType)) return IDiagramTypeConstants.DIAGRAM_TYPE_ACTIVITY_DIAGRAM;
        if ("DeploymentDiagram".equalsIgnoreCase(dType)) return IDiagramTypeConstants.DIAGRAM_TYPE_DEPLOYMENT_DIAGRAM;
        if ("ComponentDiagram".equalsIgnoreCase(dType)) return IDiagramTypeConstants.DIAGRAM_TYPE_COMPONENT_DIAGRAM;
        if ("SequenceDiagram".equalsIgnoreCase(dType)) return IDiagramTypeConstants.DIAGRAM_TYPE_INTERACTION_DIAGRAM;
        if ("ClassDiagram".equalsIgnoreCase(dType)) return IDiagramTypeConstants.DIAGRAM_TYPE_CLASS_DIAGRAM;

        // Universal lookup across all 89 IDiagramTypeConstants
        String norm = UniversalModelEngine.normalizeKey(dType);
        try {
            for (java.lang.reflect.Field f : IDiagramTypeConstants.class.getFields()) {
                if (java.lang.reflect.Modifier.isStatic(f.getModifiers()) && f.getType() == String.class
                        && f.getName().startsWith("DIAGRAM_TYPE_")) {
                    String val = (String) f.get(null);
                    if (val != null && (val.equalsIgnoreCase(dType)
                            || UniversalModelEngine.normalizeKey(val).equals(norm)
                            || UniversalModelEngine.normalizeKey(f.getName().substring("DIAGRAM_TYPE_".length())).equals(norm))) {
                        return val;
                    }
                }
            }
        } catch (Throwable ignored) {}
        return dType.trim();
    }

    private static int resolveConnectorStyle(String style) {
        if (style == null) return IConnectorUIModel.CS_RECTI_LINEAR;
        String s = style.trim().toLowerCase();
        if ("oblique".equals(s) || "straight".equals(s)) return IConnectorUIModel.CS_OBLIQUE;
        if ("curve".equals(s) || "curved".equals(s)) return IConnectorUIModel.CS_CURVE;
        if ("round_rectilinear".equals(s) || "rounded".equals(s)) return IConnectorUIModel.CS_ROUND_RECTILINEAR;
        if ("round_oblique".equals(s)) return IConnectorUIModel.CS_ROUND_OBLIQUE;
        return IConnectorUIModel.CS_RECTI_LINEAR;
    }

    // ---------------------------------------------------------
    // 1. UML Class Diagram
    // ---------------------------------------------------------
    private static boolean renderClassDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> packages = SimpleJson.listOfMaps(spec, "packages");
        List<Map<String, Object>> classes = SimpleJson.listOfMaps(spec, "classes");
        List<Map<String, Object>> relations = SimpleJson.listOfMaps(spec, "relations");

        // 1. Packages (create models & shapes first, then wire hierarchy)
        Map<String, IPackage> pkgModels = new LinkedHashMap<String, IPackage>();
        for (Map<String, Object> p : packages) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            String name = SimpleJson.str(p, "name", "Package");
            IPackage pkg = createUniquePackage(factory, name);
            setDoc(pkg, SimpleJson.str(p, "description", ""));
            pkgModels.put(id, pkg);
            modelById.put(id, pkg);
        }

        // Wire nested package models
        for (Map<String, Object> p : packages) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            String parentId = SimpleJson.str(p, "parent_id", "");
            if (!parentId.isEmpty() && pkgModels.containsKey(parentId) && pkgModels.containsKey(id)) {
                pkgModels.get(parentId).addChild(pkgModels.get(id));
                parentById.put(id, parentId);
            }
        }

        // Create package shapes
        for (Map<String, Object> p : packages) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            IPackage pkg = pkgModels.get(id);
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, pkg);
            applyHintBounds(shape, p, 60, 60, 300, 200);
            shapeById.put(id, shape);
        }
        for (Map<String, Object> p : packages) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            String parentId = SimpleJson.str(p, "parent_id", "");
            if (!parentId.isEmpty() && shapeById.containsKey(parentId) && shapeById.containsKey(id)) {
                shapeById.get(parentId).addChild(shapeById.get(id));
            }
        }

        // 2. Classes & Interfaces
        for (Map<String, Object> c : classes) {
            String id = SimpleJson.str(c, "id", SimpleJson.str(c, "name", ""));
            String name = SimpleJson.str(c, "name", "Class");
            String elemType = SimpleJson.str(c, "element_type", "Class");
            boolean isAbstract = SimpleJson.bool(c, "is_abstract", false);
            String pkgId = SimpleJson.str(c, "package_id", "");

            IClass cls = factory.createClass();
            cls.setName(name);
            cls.setAbstract(isAbstract);
            if (SimpleJson.bool(c, "is_leaf", false)) {
                try { cls.setLeaf(true); } catch (Throwable ignored) {}
            }
            if (SimpleJson.bool(c, "is_active", false)) {
                try { cls.setActive(true); } catch (Throwable ignored) {}
            }
            if ("Interface".equalsIgnoreCase(elemType)) {
                cls.addStereotype("Interface");
            } else if ("Enumeration".equalsIgnoreCase(elemType)) {
                cls.addStereotype("enumeration");
                for (String lit : SimpleJson.listOfStrings(c, "literals")) {
                    if (lit != null && !lit.trim().isEmpty()) {
                        try {
                            com.vp.plugin.model.IEnumerationLiteral el = cls.createEnumerationLiteral();
                            el.setName(lit.trim());
                        } catch (Throwable ignored) {}
                    }
                }
            } else if ("DataType".equalsIgnoreCase(elemType)) {
                cls.addStereotype("datatype");
            } else if ("PrimitiveType".equalsIgnoreCase(elemType)) {
                cls.addStereotype("primitive");
            } else if ("Signal".equalsIgnoreCase(elemType)) {
                cls.addStereotype("signal");
            } else if ("AssociationClass".equalsIgnoreCase(elemType)) {
                cls.addStereotype("associationClass");
            }
            for (String tp : SimpleJson.listOfStrings(c, "template_params")) {
                if (tp != null && !tp.trim().isEmpty()) {
                    try {
                        com.vp.plugin.model.ITemplateParameter param = factory.createTemplateParameter();
                        param.setName(tp.trim());
                        cls.addTemplateParameter(param);
                    } catch (Throwable ignored) {}
                }
            }
            setDoc(cls, SimpleJson.str(c, "description", ""));

            if (!pkgId.isEmpty() && pkgModels.containsKey(pkgId)) {
                pkgModels.get(pkgId).addChild(cls);
            }

            // Attributes
            for (Map<String, Object> a : SimpleJson.listOfMaps(c, "attributes")) {
                IAttribute attr = cls.createAttribute();
                attr.setName(SimpleJson.str(a, "name", "field"));
                String aType = SimpleJson.str(a, "type", "string");
                if (!aType.isEmpty()) attr.setType(aType);
                attr.setVisibility(SimpleJson.str(a, "visibility", "public"));
                String mult = SimpleJson.str(a, "multiplicity", "");
                if (!mult.isEmpty()) {
                    try { attr.setMultiplicity(mult); } catch (Throwable ignored) {}
                }
                if (SimpleJson.bool(a, "is_static", false)) {
                    try { attr.setScope("classifier"); } catch (Throwable ignored) {}
                }
                if (SimpleJson.bool(a, "is_readonly", false)) {
                    try { attr.setReadOnly(true); } catch (Throwable ignored) {}
                }
                if (SimpleJson.bool(a, "is_derived", false)) {
                    try { attr.setDerived(true); } catch (Throwable ignored) {}
                }
                String defVal = SimpleJson.str(a, "default_value", "");
                if (!defVal.isEmpty()) {
                    try { attr.setInitialValue(defVal); } catch (Throwable ignored) {}
                }
                setDoc(attr, SimpleJson.str(a, "description", ""));
            }

            // Methods
            for (Map<String, Object> m : SimpleJson.listOfMaps(c, "methods")) {
                IOperation op = cls.createOperation();
                op.setName(SimpleJson.str(m, "name", "method"));
                op.setVisibility(SimpleJson.str(m, "visibility", "public"));
                String ret = SimpleJson.str(m, "return_type", "void");
                if (!ret.isEmpty()) op.setReturnType(ret);
                if (SimpleJson.bool(m, "is_abstract", false)) {
                    try { op.setAbstract(true); } catch (Throwable ignored) {}
                }
                if (SimpleJson.bool(m, "is_static", false)) {
                    try { op.setScope("classifier"); } catch (Throwable ignored) {}
                }
                setDoc(op, SimpleJson.str(m, "description", ""));

                for (Map<String, Object> pm : SimpleJson.listOfMaps(m, "params")) {
                    IParameter param = op.createParameter();
                    param.setName(SimpleJson.str(pm, "name", "arg"));
                    param.setType(SimpleJson.str(pm, "type", "string"));
                    String dir = SimpleJson.str(pm, "direction", "in").toLowerCase();
                    if ("out".equals(dir)) param.setDirection(IParameter.DIRECTION_OUT);
                    else if ("inout".equals(dir)) param.setDirection(IParameter.DIRECTION_INOUT);
                    else param.setDirection(IParameter.DIRECTION_IN);
                }
            }

            modelById.put(id, cls);
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, cls);
            applyHintBounds(shape, c, 80, 80, 220, 120);
            fitLeafShape(shape);
            shapeById.put(id, shape);

            if (!pkgId.isEmpty() && shapeById.containsKey(pkgId)) {
                shapeById.get(pkgId).addChild(shape);
                parentById.put(id, pkgId);
            }
        }

        // Re-fit package container bounds tightly around fitted child classes (deepest first)
        refitContainers(packages, classes, shapeById, "package_id", 34, 26, 20);
        fixContainerZOrder(shapeById, parentById);

        // 3. Relations
        for (Map<String, Object> r : relations) {
            String srcId = SimpleJson.str(r, "source_id", "");
            String tgtId = SimpleJson.str(r, "target_id", "");
            String rType = SimpleJson.str(r, "type", "Association");
            String rName = SimpleJson.str(r, "name", "");
            String sMult = SimpleJson.str(r, "source_multiplicity", "");
            String tMult = SimpleJson.str(r, "target_multiplicity", "");

            IModelElement srcM = modelById.get(srcId);
            IModelElement tgtM = modelById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            IModelElement relModel;
            if ("Generalization".equalsIgnoreCase(rType)) {
                IGeneralization gen = factory.createGeneralization();
                // In VP OpenAPI: from = Superclass (parent), to = Subclass (child)
                gen.setFrom(tgtM);
                gen.setTo(srcM);
                relModel = gen;
                IDiagramElement conn = dm.createConnector(diagram, relModel, tgtS, srcS, null);
                styleConnector(conn, connStyle, "", false);
                continue;
            } else if ("Realization".equalsIgnoreCase(rType)) {
                IRealization real = factory.createRealization();
                // from = Interface (specification), to = Implementing Class
                real.setFrom(tgtM);
                real.setTo(srcM);
                relModel = real;
                IDiagramElement conn = dm.createConnector(diagram, relModel, tgtS, srcS, null);
                styleConnector(conn, connStyle, "", false);
                continue;
            } else if ("Usage".equalsIgnoreCase(rType) || "PackageImport".equalsIgnoreCase(rType)
                    || "PackageMerge".equalsIgnoreCase(rType) || "ElementImport".equalsIgnoreCase(rType)) {
                if ("Usage".equalsIgnoreCase(rType)) {
                    IUsage usage = factory.createUsage();
                    usage.setFrom(srcM);
                    usage.setTo(tgtM);
                    if (!rName.isEmpty()) usage.setName(rName);
                    relModel = usage;
                    IDiagramElement conn = dm.createConnector(diagram, relModel, srcS, tgtS, null);
                    styleConnector(conn, connStyle, rName.isEmpty() ? "<<use>>" : rName, false);
                } else {
                    IDependency dep = factory.createDependency();
                    dep.setFrom(srcM);
                    dep.setTo(tgtM);
                    String stereo = "PackageImport".equalsIgnoreCase(rType) ? "import"
                            : ("PackageMerge".equalsIgnoreCase(rType) ? "merge" : "access");
                    UniversalModelEngine.addStereotypeSafe(dep, stereo);
                    if (!rName.isEmpty()) dep.setName(rName);
                    IDiagramElement conn = dm.createConnector(diagram, dep, srcS, tgtS, null);
                    styleConnector(conn, connStyle, rName.isEmpty() ? ("<<" + stereo + ">>") : rName, false);
                }
                continue;
            } else if ("Dependency".equalsIgnoreCase(rType)) {
                IDependency dep = factory.createDependency();
                dep.setFrom(srcM);
                dep.setTo(tgtM);
                if (!rName.isEmpty()) dep.setName(rName);
                relModel = dep;
            } else {
                IAssociation assoc = factory.createAssociation();
                assoc.setFrom(srcM);
                assoc.setTo(tgtM);
                if (!rName.isEmpty()) assoc.setName(rName);

                IRelationshipEnd fromEnd = assoc.getFromEnd();
                IRelationshipEnd toEnd = assoc.getToEnd();
                if (fromEnd instanceof IAssociationEnd) {
                    IAssociationEnd aeFrom = (IAssociationEnd) fromEnd;
                    if ("Composition".equalsIgnoreCase(rType)) {
                        aeFrom.setAggregationKind(IAssociationEnd.AGGREGATION_KIND_COMPOSITED);
                    } else if ("Aggregation".equalsIgnoreCase(rType)) {
                        aeFrom.setAggregationKind(IAssociationEnd.AGGREGATION_KIND_AGGREGATION);
                    }
                    if (!sMult.isEmpty()) aeFrom.setMultiplicity(sMult);
                }
                if (toEnd instanceof IAssociationEnd) {
                    IAssociationEnd aeTo = (IAssociationEnd) toEnd;
                    if (!tMult.isEmpty()) aeTo.setMultiplicity(tMult);
                }
                relModel = assoc;
            }

            IDiagramElement conn = dm.createConnector(diagram, relModel, srcS, tgtS, null);
            styleConnector(conn, connStyle, rName, !sMult.isEmpty() || !tMult.isEmpty());
        }

        return !packages.isEmpty();
    }

    // ---------------------------------------------------------
    // 2. Entity-Relationship Diagram (ERD)
    // ---------------------------------------------------------
    private static void renderERDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> entities = SimpleJson.listOfMaps(spec, "entities");
        List<Map<String, Object>> views = SimpleJson.listOfMaps(spec, "views");
        List<Map<String, Object>> procedures = SimpleJson.listOfMaps(spec, "procedures");
        List<Map<String, Object>> sequences = SimpleJson.listOfMaps(spec, "sequences");
        List<Map<String, Object>> relations = SimpleJson.listOfMaps(spec, "relations");

        // Apply ERD diagram display options (Conceptual / Logical / Physical, column types, FK names, triggers, procs)
        Map<String, Object> erdOpts = SimpleJson.map(spec, "erd_options");
        if (erdOpts != null && diagram instanceof com.vp.plugin.diagram.IERDiagramUIModel) {
            com.vp.plugin.diagram.IERDiagramUIModel erdUi = (com.vp.plugin.diagram.IERDiagramUIModel) diagram;
            try {
                if (erdOpts.containsKey("data_model")) {
                    String dmStr = SimpleJson.str(erdOpts, "data_model", "physical").toLowerCase();
                    int dmVal = "conceptual".equals(dmStr) ? 0 : ("logical".equals(dmStr) ? 1 : 2);
                    erdUi.setDataModel(dmVal);
                }
                if (erdOpts.containsKey("show_column_types")) erdUi.setShowColumnTypes(SimpleJson.bool(erdOpts, "show_column_types", true));
                if (erdOpts.containsKey("show_foreign_key_names")) erdUi.setShowForeignKeyNames(SimpleJson.bool(erdOpts, "show_foreign_key_names", false));
                if (erdOpts.containsKey("show_extra_column_properties")) erdUi.setShowExtraColumnProperties(SimpleJson.bool(erdOpts, "show_extra_column_properties", true));
                if (erdOpts.containsKey("show_schema_name")) erdUi.setShowSchemaName(SimpleJson.bool(erdOpts, "show_schema_name", true));
                if (erdOpts.containsKey("show_triggers")) erdUi.setShowTriggers(SimpleJson.bool(erdOpts, "show_triggers", true));
                if (erdOpts.containsKey("show_stored_procedures")) erdUi.setShowStoredProcedures(SimpleJson.bool(erdOpts, "show_stored_procedures", true));
            } catch (Throwable ignored) {}
        }

        Map<String, IDBTable> tableById = new LinkedHashMap<String, IDBTable>();
        Map<String, List<IDBColumn>> colsByTableId = new LinkedHashMap<String, List<IDBColumn>>();
        Map<String, List<Map<String, Object>>> colSpecsByTableId = new LinkedHashMap<String, List<Map<String, Object>>>();
        List<Map<String, Object>> allTriggers = new ArrayList<Map<String, Object>>();

        for (Map<String, Object> e : entities) {
            String id = SimpleJson.str(e, "id", SimpleJson.str(e, "name", ""));
            String name = SimpleJson.str(e, "name", "table");

            IDBTable table = factory.createDBTable();
            table.setName(name);
            String dmStr = SimpleJson.str(e, "data_model", "").toLowerCase();
            if ("conceptual".equals(dmStr)) table.setDataModel(IDBTable.DATA_MODEL_CONCEPTUAL);
            else if ("logical".equals(dmStr)) table.setDataModel(IDBTable.DATA_MODEL_LOGICAL);
            else if ("physical".equals(dmStr)) table.setDataModel(IDBTable.DATA_MODEL_PHYSICAL);
            String ddlClauses = SimpleJson.str(e, "ddl_clauses", "");
            if (!ddlClauses.isEmpty()) {
                try { table.setDDLClauses(ddlClauses); } catch (Throwable ignored) {}
            }
            setDoc(table, SimpleJson.str(e, "description", ""));

            List<IDBColumn> createdCols = new ArrayList<IDBColumn>();
            Map<String, IDBColumn> colByName = new LinkedHashMap<String, IDBColumn>();
            List<Map<String, Object>> colSpecs = SimpleJson.listOfMaps(e, "columns");

            for (Map<String, Object> c : colSpecs) {
                IDBColumn col = table.createDBColumn();
                String cname = SimpleJson.str(c, "name", "col");
                col.setName(cname);
                String typeName = SimpleJson.str(c, "type_name", SimpleJson.str(c, "type", "varchar"));
                int vpTypeInt = SimpleJson.num(c, "vp_type", 27);
                int length = SimpleJson.num(c, "length", 0);
                int scale = SimpleJson.num(c, "scale", 0);

                boolean isPk = SimpleJson.bool(c, "is_pk", false);
                boolean isNullable = !isPk && SimpleJson.bool(c, "is_nullable", true);
                boolean isUnique = !isPk && SimpleJson.bool(c, "is_unique", false);

                boolean typed = false;
                try {
                    typed = col.setType(typeName, length, scale);
                } catch (Throwable ignored) {}
                if (!typed) {
                    try {
                        col.setType(vpTypeInt);
                        col.setTypeName(typeName);
                        if (length > 0) col.setLength(length);
                        if (scale > 0) col.setScale(scale);
                    } catch (Throwable ignored) {}
                }
                col.setPrimaryKey(isPk);
                col.setNullable(isNullable);
                col.setUnique(isUnique);
                String defVal = SimpleJson.str(c, "default_value", "");
                if (!defVal.isEmpty()) {
                    try { col.setDefaultValue(defVal); } catch (Throwable ignored) {}
                }
                String chk = SimpleJson.str(c, "check_constraint", "");
                if (!chk.isEmpty()) {
                    try { col.setCheckConstraint(chk); } catch (Throwable ignored) {}
                }
                String idGen = SimpleJson.str(c, "id_generator", "");
                if (!idGen.isEmpty()) {
                    try { col.setIdGenerator(idGen); } catch (Throwable ignored) {}
                }
                setDoc(col, SimpleJson.str(c, "description", ""));
                createdCols.add(col);
                colByName.put(cname.toLowerCase(), col);
            }

            // Table-level Indexes
            for (Map<String, Object> idxSpec : SimpleJson.listOfMaps(e, "indexes")) {
                try {
                    com.vp.plugin.model.IDBIndex idx = table.createDBIndex();
                    idx.setName(SimpleJson.str(idxSpec, "name", "idx_" + name));
                    idx.setUnique(SimpleJson.bool(idxSpec, "is_unique", false));
                    for (String ic : SimpleJson.listOfStrings(idxSpec, "columns")) {
                        IDBColumn matched = colByName.get(ic.trim().toLowerCase());
                        if (matched != null) idx.addColumn(matched);
                    }
                } catch (Throwable ignored) {}
            }

            // Table-level CHECK constraints
            for (String chkExpr : SimpleJson.listOfStrings(e, "check_constraints")) {
                if (chkExpr == null || chkExpr.trim().isEmpty()) continue;
                try {
                    com.vp.plugin.model.IDBCheckConstraint cc = factory.createDBCheckConstraint();
                    cc.setName("chk_" + name);
                    cc.setCheckConstraint(chkExpr.trim());
                    table.addConstraint(cc);
                } catch (Throwable ignored) {}
            }

            // Collect triggers attached to this table
            for (Map<String, Object> tr : SimpleJson.listOfMaps(e, "triggers")) {
                Map<String, Object> copy = new LinkedHashMap<String, Object>(tr);
                copy.put("table_name", name);
                allTriggers.add(copy);
            }

            tableById.put(id, table);
            colsByTableId.put(id, createdCols);
            colSpecsByTableId.put(id, colSpecs);
            modelById.put(id, table);

            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, table);
            applyHintBounds(shape, e, 60, 60, 240, 140);
            fitLeafShape(shape);
            shapeById.put(id, shape);
        }

        // Database Views (IDBView)
        for (Map<String, Object> v : views) {
            String id = SimpleJson.str(v, "id", SimpleJson.str(v, "name", ""));
            String vName = SimpleJson.str(v, "name", "view");
            com.vp.plugin.model.IDBView view = factory.createDBView();
            view.setName(vName);
            String sql = SimpleJson.str(v, "sql", "");
            if (!sql.isEmpty()) {
                try {
                    UniversalModelEngine.invokeFlexibleSetter(view, "setCustomizedCreateStatement", Boolean.TRUE);
                    UniversalModelEngine.invokeFlexibleSetter(view, "setCreateStatement", sql);
                } catch (Throwable ignored) {}
            }
            for (Map<String, Object> vc : SimpleJson.listOfMaps(v, "columns")) {
                IDBColumn col = view.createDBColumn();
                col.setName(SimpleJson.str(vc, "name", "col"));
                String tn = SimpleJson.str(vc, "type_name", SimpleJson.str(vc, "type", "varchar"));
                try { col.setType(tn, SimpleJson.num(vc, "length", 0), SimpleJson.num(vc, "scale", 0)); } catch (Throwable ignored) {}
            }
            setDoc(view, SimpleJson.str(v, "description", ""));
            modelById.put(id, view);
            IShapeUIModel vShape = (IShapeUIModel) dm.createDiagramElement(diagram, view);
            applyHintBounds(vShape, v, 80, 420, 230, 100);
            fitLeafShape(vShape);
            shapeById.put(id, vShape);
        }

        // Database Triggers container (IDBTriggerContainer + IDBTrigger)
        if (!allTriggers.isEmpty()) {
            try {
                com.vp.plugin.model.IDBTriggerContainer tc = factory.createDBTriggerContainer();
                tc.setName("Triggers");
                for (Map<String, Object> tr : allTriggers) {
                    com.vp.plugin.model.IDBTrigger dbt = tc.createDBTrigger();
                    String tName = SimpleJson.str(tr, "name", "trg");
                    String timing = SimpleJson.str(tr, "timing", "AFTER");
                    String events = SimpleJson.str(tr, "events", "INSERT");
                    String tbl = SimpleJson.str(tr, "table_name", "");
                    String stmt = SimpleJson.str(tr, "statement", "");
                    dbt.setName(tName);
                    if (stmt.isEmpty()) {
                        stmt = "CREATE TRIGGER " + tName + " " + timing + " " + events + (tbl.isEmpty() ? "" : (" ON " + tbl));
                    }
                    dbt.setCreateStatement(stmt);
                }
                IShapeUIModel tcShape = (IShapeUIModel) dm.createDiagramElement(diagram, tc);
                tcShape.setBounds(60, 560, 240, Math.max(80, 45 + allTriggers.size() * 22));
                fitLeafShape(tcShape);
            } catch (Throwable ignored) {}
        }

        // Stored Procedures / Functions (IProcedureContainer + IProcedure)
        if (!procedures.isEmpty()) {
            try {
                com.vp.plugin.model.IProcedureContainer pc = factory.createProcedureContainer();
                pc.setName("Stored Procedures");
                for (Map<String, Object> p : procedures) {
                    com.vp.plugin.model.IProcedure proc = pc.createProcedure();
                    String pName = SimpleJson.str(p, "name", "sp_proc");
                    proc.setName(pName);
                    String stmt = SimpleJson.str(p, "statement", "");
                    if (!stmt.isEmpty()) proc.setCreateStatement(stmt);
                    for (String paramStr : SimpleJson.listOfStrings(p, "params")) {
                        if (paramStr == null || paramStr.trim().isEmpty()) continue;
                        com.vp.plugin.model.IProcedureParameter pp = proc.createProcedureParameter();
                        pp.setName(paramStr.trim());
                    }
                }
                Map<String, Object> firstP = procedures.get(0);
                IShapeUIModel pcShape = (IShapeUIModel) dm.createDiagramElement(diagram, pc);
                applyHintBounds(pcShape, firstP, 340, 420, 240, Math.max(80, 45 + procedures.size() * 24));
                fitLeafShape(pcShape);
            } catch (Throwable ignored) {}
        }

        // Database Sequences (IDBSequence)
        for (Map<String, Object> sq : sequences) {
            try {
                String id = SimpleJson.str(sq, "id", SimpleJson.str(sq, "name", ""));
                com.vp.plugin.model.IDBSequence seq = factory.createDBSequence();
                seq.setName(SimpleJson.str(sq, "name", "seq_id"));
                seq.setStartWith(SimpleJson.str(sq, "start_with", "1"));
                seq.setIncrementBy(SimpleJson.str(sq, "increment_by", "1"));
                String minV = SimpleJson.str(sq, "min_value", "");
                String maxV = SimpleJson.str(sq, "max_value", "");
                if (!minV.isEmpty()) seq.setMinValue(minV);
                if (!maxV.isEmpty()) seq.setMaxValue(maxV);
                modelById.put(id, seq);
                IShapeUIModel sShape = (IShapeUIModel) dm.createDiagramElement(diagram, seq);
                applyHintBounds(sShape, sq, 620, 420, 190, 68);
                fitLeafShape(sShape);
                shapeById.put(id, sShape);
            } catch (Throwable ignored) {}
        }

        // Foreign Key relationships (track bound FKs and strip any VP auto-generated duplicate columns)
        java.util.Set<IDBColumn> usedFkCols = new java.util.HashSet<IDBColumn>();
        for (Map<String, Object> r : relations) {
            String srcId = SimpleJson.str(r, "source_id", "");
            String tgtId = SimpleJson.str(r, "target_id", "");
            String rType = SimpleJson.str(r, "type", "1:N");

            IDBTable srcT = tableById.get(srcId);
            IDBTable tgtT = tableById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcT == null || tgtT == null || srcS == null || tgtS == null) continue;

            // Normalize direction so Parent (1) -> Child (0..*) in VP
            String parentId = srcId;
            String childId = tgtId;
            IDBTable parentT = srcT;
            IDBTable childT = tgtT;
            IShapeUIModel parentS = srcS;
            IShapeUIModel childS = tgtS;
            String fromMult = "1";
            String toMult = "0..*";

            if ("1:1".equals(rType)) {
                fromMult = "1";
                toMult = "1";
            } else if ("N:1".equals(rType) || "M:1".equals(rType)) {
                // Flip so parent is 'from' (1) and child is 'to' (0..*)
                parentId = tgtId;
                childId = srcId;
                parentT = tgtT;
                childT = srcT;
                parentS = tgtS;
                childS = srcS;
                fromMult = "1";
                toMult = "0..*";
            } else if ("M:N".equals(rType) || "N:M".equals(rType)) {
                fromMult = "0..*";
                toMult = "0..*";
            }

            // Detect identifying FK (child FK column is also PK) and bind exact existing column
            IDBColumn parentPk = findPrimaryKeyColumn(colsByTableId.get(parentId), colSpecsByTableId.get(parentId));
            IDBColumn childFk = findMatchingForeignKeyColumn(
                    parentT.getName(),
                    parentPk != null ? parentPk.getName() : "",
                    colsByTableId.get(childId),
                    colSpecsByTableId.get(childId),
                    usedFkCols
            );
            boolean identifying = SimpleJson.bool(r, "identifying", false) || (childFk != null && childFk.isPrimaryKey());

            // Snapshot child columns before creating FK so any VP auto-generated duplicate column can be removed
            java.util.Set<IDBColumn> existingChildCols = new java.util.HashSet<IDBColumn>();
            IDBColumn[] beforeArr = childT.toDBColumnArray();
            if (beforeArr != null) {
                for (IDBColumn c : beforeArr) existingChildCols.add(c);
            }

            IDBForeignKey fk = factory.createDBForeignKey();
            fk.setFrom(parentT);
            fk.setTo(childT);
            fk.setFromMultiplicity(SimpleJson.str(r, "source_multiplicity", fromMult));
            fk.setToMultiplicity(SimpleJson.str(r, "target_multiplicity", toMult));
            fk.setIdentifying(identifying);
            String fkLabel = SimpleJson.str(r, "name", "");
            fk.setName(fkLabel);
            String onDel = SimpleJson.str(r, "on_delete", "");
            if (!onDel.isEmpty()) {
                try { fk.setOnDelete(onDel); } catch (Throwable ignored) {}
            }
            String onUpd = SimpleJson.str(r, "on_update", "");
            if (!onUpd.isEmpty()) {
                try { fk.setOnUpdate(onUpd); } catch (Throwable ignored) {}
            }
            setDoc(fk, SimpleJson.str(r, "description", ""));

            if (childFk != null && parentPk != null) {
                usedFkCols.add(childFk);
                try {
                    IDBForeignKeyConstraint constraint = factory.createDBForeignKeyConstraint();
                    constraint.setForeignKey(fk);
                    constraint.setRefColumn(parentPk);
                    childFk.addForeignKeyConstraint(constraint);
                } catch (Throwable ignored) {}
            }

            IDiagramElement conn = dm.createConnector(diagram, fk, parentS, childS, null);
            styleConnector(conn, connStyle, fkLabel, false);

            // Remove any duplicate auto-generated FK columns VP appended when we already bound childFk
            if (childFk != null) {
                IDBColumn[] afterArr = childT.toDBColumnArray();
                if (afterArr != null) {
                    for (IDBColumn c : afterArr) {
                        if (!existingChildCols.contains(c)) {
                            try {
                                childT.removeDBColumn(c);
                                c.delete();
                            } catch (Throwable ignored) {}
                        }
                    }
                }
                fitLeafShape(childS);
            }
        }
    }

    private static IDBColumn findPrimaryKeyColumn(List<IDBColumn> cols, List<Map<String, Object>> specs) {
        if (cols == null) return null;
        for (int i = 0; i < cols.size(); i++) {
            if (specs != null && i < specs.size() && SimpleJson.bool(specs.get(i), "is_pk", false)) {
                return cols.get(i);
            }
        }
        return cols.isEmpty() ? null : cols.get(0);
    }

    private static IDBColumn findMatchingForeignKeyColumn(
            String parentName,
            String parentPkName,
            List<IDBColumn> childCols,
            List<Map<String, Object>> childSpecs,
            java.util.Set<IDBColumn> usedFkCols
    ) {
        if (childCols == null || childSpecs == null) return null;
        String pLower = (parentName != null ? parentName.toLowerCase() : "");
        String pkLower = (parentPkName != null ? parentPkName.toLowerCase() : "");
        List<String> stems = new ArrayList<String>();
        for (String src : new String[]{pkLower, pLower}) {
            for (String tok : src.split("[\\s_\\-]+")) {
                tok = tok.trim();
                if (tok.length() < 3 || "id".equals(tok)) continue;
                int stemLen = tok.length() >= 5 ? Math.min(5, tok.length() - 1) : tok.length();
                stems.add(tok.substring(0, stemLen));
            }
        }

        IDBColumn fallbackUnused = null;
        IDBColumn bestMatch = null;
        int bestScore = 0;

        for (int i = 0; i < childCols.size() && i < childSpecs.size(); i++) {
            boolean isFk = SimpleJson.bool(childSpecs.get(i), "is_fk", false);
            if (!isFk) continue;
            IDBColumn col = childCols.get(i);
            if (usedFkCols.contains(col)) continue;
            if (fallbackUnused == null) fallbackUnused = col;

            String cName = col.getName() != null ? col.getName().toLowerCase() : "";
            if (!pkLower.isEmpty() && cName.equals(pkLower)) {
                return col;
            }
            int score = 0;
            for (String stem : stems) {
                if (cName.contains(stem)) score++;
            }
            if (score > bestScore) {
                bestScore = score;
                bestMatch = col;
            }
        }
        return bestMatch != null ? bestMatch : fallbackUnused;
    }

    // ---------------------------------------------------------
    // 3. Use Case Diagram
    // ---------------------------------------------------------
    private static boolean renderUseCaseDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        Map<String, Object> sbSpec = SimpleJson.map(spec, "system_boundary");
        List<Map<String, Object>> actors = SimpleJson.listOfMaps(spec, "actors");
        List<Map<String, Object>> useCases = SimpleJson.listOfMaps(spec, "use_cases");
        List<Map<String, Object>> relations = SimpleJson.listOfMaps(spec, "relations");

        ISystem sysModel = null;
        IShapeUIModel sysShape = null;
        String sysId = "";
        List<String> enclosedIds = new ArrayList<String>();
        if (sbSpec != null) {
            sysId = SimpleJson.str(sbSpec, "id", "system_boundary");
            sysModel = factory.createSystem();
            sysModel.setName(SimpleJson.str(sbSpec, "name", "System"));
            sysShape = (IShapeUIModel) dm.createDiagramElement(diagram, sysModel);
            applyHintBounds(sysShape, sbSpec, 280, 30, 620, 480);
            try {
                // Keep Visual Paradigm's native sky-blue System Boundary fill; only align caption at top inside
                if (sysShape instanceof ISystemUIModel) {
                    ((ISystemUIModel) sysShape).setCaptionAlignment(ISystemUIModel.INNER_TOP);
                }
                sysShape.setRequestResetCaption(true);
                sysShape.setRequestResetCaptionSize(true);
            } catch (Throwable ignored) {}
            enclosedIds = SimpleJson.listOfStrings(sbSpec, "use_case_ids");
            modelById.put(sysId, sysModel);
            shapeById.put(sysId, sysShape);
        }

        for (Map<String, Object> a : actors) {
            String id = SimpleJson.str(a, "id", SimpleJson.str(a, "name", ""));
            IActor actor = factory.createActor();
            actor.setName(SimpleJson.str(a, "name", "Actor"));
            setDoc(actor, SimpleJson.str(a, "description", ""));
            modelById.put(id, actor);

            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, actor);
            applyHintBounds(shape, a, 80, 100, 50, 80);
            shape.setRequestResetCaption(true);
            shape.setRequestResetCaptionSize(true);
            shapeById.put(id, shape);
        }

        List<IShapeUIModel> enclosedShapes = new ArrayList<IShapeUIModel>();
        for (Map<String, Object> uc : useCases) {
            String id = SimpleJson.str(uc, "id", SimpleJson.str(uc, "name", ""));
            IUseCase ucModel = factory.createUseCase();
            ucModel.setName(SimpleJson.str(uc, "name", "UseCase"));
            setDoc(ucModel, SimpleJson.str(uc, "description", ""));

            boolean insideBoundary = (sysModel != null) && (enclosedIds.isEmpty() || enclosedIds.contains(id));
            if (insideBoundary) {
                sysModel.addChild(ucModel);
            }
            modelById.put(id, ucModel);

            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, ucModel);
            applyHintBounds(shape, uc, 340, 80, 220, 65);
            shape.setRequestResetCaption(true);
            shape.setRequestResetCaptionSize(true);
            shapeById.put(id, shape);

            if (insideBoundary && sysShape != null) {
                sysShape.addChild(shape);
                parentById.put(id, sysId);
                enclosedShapes.add(shape);
            }
        }

        // Fit System Boundary around enclosed Use Cases cleanly
        if (sysShape != null && !enclosedShapes.isEmpty()) {
            int minX = Integer.MAX_VALUE, minY = Integer.MAX_VALUE;
            int maxX = Integer.MIN_VALUE, maxY = Integer.MIN_VALUE;
            for (IShapeUIModel s : enclosedShapes) {
                minX = Math.min(minX, s.getX());
                minY = Math.min(minY, s.getY());
                maxX = Math.max(maxX, s.getX() + s.getWidth());
                maxY = Math.max(maxY, s.getY() + s.getHeight());
            }
            sysShape.setBounds(Math.max(180, minX - 45), Math.max(20, minY - 55), (maxX - minX) + 90, (maxY - minY) + 95);
        }

        for (Map<String, Object> r : relations) {
            String srcId = SimpleJson.str(r, "source_id", "");
            String tgtId = SimpleJson.str(r, "target_id", "");
            String rType = SimpleJson.str(r, "type", "Association");

            IModelElement srcM = modelById.get(srcId);
            IModelElement tgtM = modelById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            if ("Include".equalsIgnoreCase(rType)) {
                IInclude inc = factory.createInclude();
                inc.setFrom(srcM);
                inc.setTo(tgtM);
                IDiagramElement conn = dm.createConnector(diagram, inc, srcS, tgtS, null);
                styleConnector(conn, IConnectorUIModel.CS_OBLIQUE, "<<include>>", false);
            } else if ("Extend".equalsIgnoreCase(rType)) {
                IExtend ext = factory.createExtend();
                // In VP OpenAPI: from = Base (extended) UseCase, to = Extension UseCase
                ext.setFrom(tgtM);
                ext.setTo(srcM);
                String epName = SimpleJson.str(r, "extension_point", "").trim();
                if (epName.isEmpty() && srcM.getName() != null && !srcM.getName().trim().isEmpty()) {
                    epName = srcM.getName().trim();
                }
                if (!epName.isEmpty()) {
                    try {
                        IExtensionPoint ep = ext.getExtensionPoint();
                        if (ep == null) {
                            ep = factory.createExtensionPoint();
                            tgtM.addChild(ep);
                            ext.setExtensionPoint(ep);
                        }
                        ep.setName(epName);
                    } catch (Throwable ignored) {}
                }
                IDiagramElement conn = dm.createConnector(diagram, ext, tgtS, srcS, null);
                styleConnector(conn, IConnectorUIModel.CS_OBLIQUE, "<<extend>>", false);
                // Ensure the base UseCase oval has enough height for its named extension point
                try {
                    if (tgtS.getHeight() < 86) {
                        tgtS.setBounds(tgtS.getX(), tgtS.getY(), Math.max(tgtS.getWidth(), 250), 90);
                    }
                } catch (Throwable ignored) {}
            } else if ("Generalization".equalsIgnoreCase(rType)) {
                IGeneralization gen = factory.createGeneralization();
                gen.setFrom(tgtM);
                gen.setTo(srcM);
                IDiagramElement conn = dm.createConnector(diagram, gen, tgtS, srcS, null);
                styleConnector(conn, IConnectorUIModel.CS_OBLIQUE, "", false);
            } else {
                IAssociation assoc = factory.createAssociation();
                assoc.setFrom(srcM);
                assoc.setTo(tgtM);
                IDiagramElement conn = dm.createConnector(diagram, assoc, srcS, tgtS, null);
                styleConnector(conn, IConnectorUIModel.CS_OBLIQUE, "", false);
            }
        }

        return sysShape != null;
    }

    // ---------------------------------------------------------
    // 4. State Machine Diagram (supports nested Composite States)
    // ---------------------------------------------------------
    private static boolean renderStateDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> states = SimpleJson.listOfMaps(spec, "states");
        List<Map<String, Object>> transitions = SimpleJson.listOfMaps(spec, "transitions");
        boolean hasComposite = false;

        // Pass 1: create state models
        for (Map<String, Object> s : states) {
            String id = SimpleJson.str(s, "id", SimpleJson.str(s, "name", ""));
            String name = SimpleJson.str(s, "name", "State");
            String stType = SimpleJson.str(s, "type", "State");

            IModelElement model;
            if ("Initial".equalsIgnoreCase(stType)) {
                IInitialPseudoState init = factory.createInitialPseudoState();
                init.setName(name);
                model = init;
            } else if ("Final".equalsIgnoreCase(stType)) {
                IFinalState2 fin = factory.createFinalState2();
                fin.setName(name);
                model = fin;
            } else if ("Choice".equalsIgnoreCase(stType) || "Junction".equalsIgnoreCase(stType)
                    || "Fork".equalsIgnoreCase(stType) || "Join".equalsIgnoreCase(stType)
                    || "ShallowHistory".equalsIgnoreCase(stType) || "DeepHistory".equalsIgnoreCase(stType)
                    || "EntryPoint".equalsIgnoreCase(stType) || "ExitPoint".equalsIgnoreCase(stType)
                    || "Terminate".equalsIgnoreCase(stType) || "Region".equalsIgnoreCase(stType)
                    || "Submachine".equalsIgnoreCase(stType)) {
                String vpType = "Submachine".equalsIgnoreCase(stType) ? "SubmachineState2" : stType;
                model = UniversalModelEngine.createModelElement(vpType, null);
                if (model == null) {
                    model = factory.createState2();
                }
                model.setName(name);
            } else {
                IState2 st = factory.createState2();
                st.setName(name);
                String entry = SimpleJson.str(s, "entry", "");
                String doAct = SimpleJson.str(s, "do", "");
                String exit = SimpleJson.str(s, "exit", "");
                if (!entry.isEmpty()) {
                    IActivity a = factory.createActivity();
                    a.setName(entry);
                    st.setEntry(a);
                }
                if (!doAct.isEmpty()) {
                    IActivity a = factory.createActivity();
                    a.setName(doAct);
                    st.setDoActivity(a);
                }
                if (!exit.isEmpty()) {
                    IActivity a = factory.createActivity();
                    a.setName(exit);
                    st.setExit(a);
                }
                model = st;
            }
            setDoc(model, SimpleJson.str(s, "description", ""));
            modelById.put(id, model);
        }

        // Pass 2: wire nested composite state models
        for (Map<String, Object> s : states) {
            String id = SimpleJson.str(s, "id", SimpleJson.str(s, "name", ""));
            String parentId = SimpleJson.str(s, "parent_id", "");
            if (!parentId.isEmpty() && !id.equals(parentId) && modelById.containsKey(parentId) && modelById.containsKey(id)) {
                modelById.get(parentId).addChild(modelById.get(id));
                hasComposite = true;
            }
        }

        // Pass 3: create shapes
        List<Map<String, Object>> parentStates = new ArrayList<Map<String, Object>>();
        List<Map<String, Object>> childStates = new ArrayList<Map<String, Object>>();
        for (Map<String, Object> s : states) {
            String id = SimpleJson.str(s, "id", SimpleJson.str(s, "name", ""));
            String stType = SimpleJson.str(s, "type", "State");
            boolean isLeafText = "State".equalsIgnoreCase(stType) || "Submachine".equalsIgnoreCase(stType);
            boolean isParent = false;
            for (Map<String, Object> other : states) {
                if (id.equals(SimpleJson.str(other, "parent_id", "")) && !id.equals(SimpleJson.str(other, "id", SimpleJson.str(other, "name", "")))) {
                    isParent = true;
                    break;
                }
            }
            if (isParent) {
                parentStates.add(s);
            } else {
                childStates.add(s);
            }
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, modelById.get(id));
            applyHintBounds(shape, s, 80, 140, isParent ? 360 : (isLeafText ? 160 : 24), isParent ? 260 : (isLeafText ? 65 : 24));
            if (isLeafText && !isParent) {
                fitLeafShape(shape);
            }
            shapeById.put(id, shape);
        }

        // Pass 4: attach nested child shapes inside parent composite state
        if (hasComposite) {
            for (Map<String, Object> s : states) {
                String id = SimpleJson.str(s, "id", SimpleJson.str(s, "name", ""));
                String parentId = SimpleJson.str(s, "parent_id", "");
                if (!parentId.isEmpty() && !id.equals(parentId) && shapeById.containsKey(parentId) && shapeById.containsKey(id)) {
                    shapeById.get(parentId).addChild(shapeById.get(id));
                }
            }
            refitContainers(parentStates, childStates, shapeById, "parent_id", 40, 35, 30);
        }

        for (Map<String, Object> tr : transitions) {
            String srcId = SimpleJson.str(tr, "source_id", "");
            String tgtId = SimpleJson.str(tr, "target_id", "");
            String trigger = SimpleJson.str(tr, "trigger", "");
            String guard = SimpleJson.str(tr, "guard", "");
            String effect = SimpleJson.str(tr, "effect", "");

            IModelElement srcM = modelById.get(srcId);
            IModelElement tgtM = modelById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            ITransition2 t = factory.createTransition2();
            t.setFrom(srcM);
            t.setTo(tgtM);

            String label = trigger;
            if (!guard.isEmpty()) {
                String gFmt = guard.startsWith("[") ? guard : "[" + guard + "]";
                label = label.isEmpty() ? gFmt : (label + " " + gFmt);
                try {
                    IConstraintElement c = factory.createConstraintElement();
                    c.setName(guard.replace("[", "").replace("]", "").trim());
                    t.setGuard(c);
                } catch (Throwable ignored) {}
            }
            if (!effect.isEmpty()) {
                label = label.isEmpty() ? ("/ " + effect) : (label + " / " + effect);
                try {
                    IActivity effAct = factory.createActivity();
                    effAct.setName(effect);
                    t.setEffect(effAct);
                } catch (Throwable ignored) {}
            }
            if (!label.isEmpty()) {
                t.setName(label);
            }

            IDiagramElement conn = dm.createConnector(diagram, t, srcS, tgtS, null);
            styleConnector(conn, connStyle, label, false);
        }
        return hasComposite;
    }

    // ---------------------------------------------------------
    // 5. Activity Diagram
    // ---------------------------------------------------------
    private static boolean renderActivityDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> partitions = SimpleJson.listOfMaps(spec, "partitions");
        List<Map<String, Object>> nodes = SimpleJson.listOfMaps(spec, "nodes");
        List<Map<String, Object>> flows = SimpleJson.listOfMaps(spec, "flows");

        Map<String, IActivityPartition> partModels = new LinkedHashMap<String, IActivityPartition>();
        Map<String, IShapeUIModel> partShapes = new LinkedHashMap<String, IShapeUIModel>();

        if (!partitions.isEmpty()) {
            IActivitySwimlane2 swimlane = factory.createActivitySwimlane2();
            swimlane.setName("Swimlanes");
            IShapeUIModel swimShape = (IShapeUIModel) dm.createDiagramElement(diagram, swimlane);

            int minX = Integer.MAX_VALUE, minY = Integer.MAX_VALUE;
            int maxX = Integer.MIN_VALUE, maxY = Integer.MIN_VALUE;

            for (Map<String, Object> p : partitions) {
                String pid = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
                IActivityPartition part = factory.createActivityPartition();
                part.setName(SimpleJson.str(p, "name", "Lane"));
                setDoc(part, SimpleJson.str(p, "description", ""));
                swimlane.addVerticalPartition(part);
                partModels.put(pid, part);
                modelById.put(pid, part);

                IShapeUIModel pShape = (IShapeUIModel) dm.createDiagramElement(diagram, part);
                applyHintBounds(pShape, p, 60, 60, 300, 500);
                swimShape.addChild(pShape);
                partShapes.put(pid, pShape);
                shapeById.put(pid, pShape);

                minX = Math.min(minX, pShape.getX());
                minY = Math.min(minY, pShape.getY());
                maxX = Math.max(maxX, pShape.getX() + pShape.getWidth());
                maxY = Math.max(maxY, pShape.getY() + pShape.getHeight());
            }

            if (minX < Integer.MAX_VALUE) {
                swimShape.setBounds(minX, minY, maxX - minX, maxY - minY);
            }
        }

        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String name = SimpleJson.str(n, "name", "Action");
            String nType = SimpleJson.str(n, "type", "Action");
            String partId = SimpleJson.str(n, "partition_id", "");

            IModelElement model;
            boolean fitText = false;
            int defW = 160, defH = 48;

            if ("Initial".equalsIgnoreCase(nType)) {
                IInitialNode m = factory.createInitialNode();
                m.setName(name);
                model = m;
                defW = 24; defH = 24;
            } else if ("Final".equalsIgnoreCase(nType)) {
                IActivityFinalNode m = factory.createActivityFinalNode();
                m.setName(name);
                model = m;
                defW = 24; defH = 24;
            } else if ("FlowFinal".equalsIgnoreCase(nType)) {
                IFlowFinalNode m = factory.createFlowFinalNode();
                m.setName(name);
                model = m;
                defW = 24; defH = 24;
            } else if ("Decision".equalsIgnoreCase(nType)) {
                IDecisionNode m = factory.createDecisionNode();
                m.setName(name);
                model = m;
                defW = 36; defH = 36;
            } else if ("Merge".equalsIgnoreCase(nType)) {
                IMergeNode m = factory.createMergeNode();
                m.setName(name);
                model = m;
                defW = 36; defH = 36;
            } else if ("Fork".equalsIgnoreCase(nType)) {
                IForkNode m = factory.createForkNode();
                m.setName(name);
                model = m;
                defW = 90; defH = 10;
            } else if ("Join".equalsIgnoreCase(nType)) {
                IJoinNode m = factory.createJoinNode();
                m.setName(name);
                model = m;
                defW = 90; defH = 10;
            } else if ("CallBehavior".equalsIgnoreCase(nType) || "SendSignal".equalsIgnoreCase(nType)
                    || "AcceptEvent".equalsIgnoreCase(nType) || "AcceptTimeEvent".equalsIgnoreCase(nType)
                    || "ObjectNode".equalsIgnoreCase(nType) || "DataStore".equalsIgnoreCase(nType)
                    || "CentralBuffer".equalsIgnoreCase(nType)) {
                String vpActType = "CallBehavior".equalsIgnoreCase(nType) ? "CallBehaviorAction"
                        : ("SendSignal".equalsIgnoreCase(nType) ? "SendSignalAction"
                        : ("AcceptEvent".equalsIgnoreCase(nType) ? "AcceptEventAction"
                        : ("AcceptTimeEvent".equalsIgnoreCase(nType) ? "AcceptTimeEventAction"
                        : ("DataStore".equalsIgnoreCase(nType) ? "DataStoreNode"
                        : ("CentralBuffer".equalsIgnoreCase(nType) ? "CentralBufferNode" : "ObjectNode")))));
                model = UniversalModelEngine.createModelElement(vpActType, null);
                if (model == null) model = factory.createActivityAction();
                model.setName(name);
                fitText = !"AcceptTimeEvent".equalsIgnoreCase(nType);
                if ("AcceptTimeEvent".equalsIgnoreCase(nType)) { defW = 36; defH = 44; }
            } else {
                IActivityAction m = factory.createActivityAction();
                m.setName(name);
                model = m;
                fitText = true;
            }
            setDoc(model, SimpleJson.str(n, "description", ""));
            modelById.put(id, model);

            if (!partId.isEmpty() && partModels.containsKey(partId)) {
                try {
                    partModels.get(partId).addContainedElement(model);
                } catch (Throwable ignored) {}
            }

            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, model);
            applyHintBounds(shape, n, 120, 120, defW, defH);
            if (fitText) {
                fitLeafShape(shape);
            }
            shapeById.put(id, shape);

            if (!partId.isEmpty() && partShapes.containsKey(partId)) {
                partShapes.get(partId).addChild(shape);
            }
        }

        for (Map<String, Object> f : flows) {
            String srcId = SimpleJson.str(f, "source_id", "");
            String tgtId = SimpleJson.str(f, "target_id", "");
            String fType = SimpleJson.str(f, "type", "ControlFlow");
            String guard = SimpleJson.str(f, "guard", "");
            String fName = SimpleJson.str(f, "name", "");

            IModelElement srcM = modelById.get(srcId);
            IModelElement tgtM = modelById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            String label = !guard.isEmpty() ? guard : fName;
            if ("ObjectFlow".equalsIgnoreCase(fType)) {
                IObjectFlow of = factory.createObjectFlow();
                of.setFrom(srcM);
                of.setTo(tgtM);
                if (!label.isEmpty()) of.setName(label);
                IDiagramElement conn = dm.createConnector(diagram, of, srcS, tgtS, null);
                styleConnector(conn, connStyle, label, false);
            } else {
                IControlFlow cf = factory.createControlFlow();
                cf.setFrom(srcM);
                cf.setTo(tgtM);
                if (!guard.isEmpty()) {
                    cf.setGuard(guard.replace("[", "").replace("]", "").trim());
                } else if (!fName.isEmpty()) {
                    cf.setName(fName);
                }
                IDiagramElement conn = dm.createConnector(diagram, cf, srcS, tgtS, null);
                styleConnector(conn, connStyle, label, false);
            }
        }

        return !partitions.isEmpty();
    }

    // ---------------------------------------------------------
    // 6. Deployment Diagram
    // ---------------------------------------------------------
    private static boolean renderDeploymentDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> nodes = SimpleJson.listOfMaps(spec, "nodes");
        List<Map<String, Object>> artifacts = SimpleJson.listOfMaps(spec, "artifacts");
        List<Map<String, Object>> relations = SimpleJson.listOfMaps(spec, "relations");

        Map<String, IModelElement> nodeModels = new LinkedHashMap<String, IModelElement>();
        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String name = SimpleJson.str(n, "name", "Node");
            String nType = SimpleJson.str(n, "node_type", "Node");

            IModelElement node;
            if ("DeploymentSpecification".equalsIgnoreCase(nType)) {
                com.vp.plugin.model.IDeploymentSpecification ds = factory.createDeploymentSpecification();
                ds.setName(name);
                String depLoc = SimpleJson.str(n, "deployment_location", "");
                String execLoc = SimpleJson.str(n, "execution_location", "");
                if (!depLoc.isEmpty()) ds.setDeploymentLocation(depLoc);
                if (!execLoc.isEmpty()) ds.setExecutionLocation(execLoc);
                node = ds;
            } else if ("Component".equalsIgnoreCase(nType)) {
                IComponent comp = factory.createComponent();
                comp.setName(name);
                node = comp;
            } else {
                INode nNode = factory.createNode();
                nNode.setName(name);
                if ("Device".equalsIgnoreCase(nType)) {
                    nNode.addStereotype("device");
                } else if ("ExecutionEnvironment".equalsIgnoreCase(nType)) {
                    nNode.addStereotype("executionEnvironment");
                }
                node = nNode;
            }
            setDoc(node, SimpleJson.str(n, "description", ""));
            nodeModels.put(id, node);
            modelById.put(id, node);
        }

        // Wire nested node models
        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String parentId = SimpleJson.str(n, "parent_id", "");
            if (!parentId.isEmpty() && nodeModels.containsKey(parentId) && nodeModels.containsKey(id)) {
                nodeModels.get(parentId).addChild(nodeModels.get(id));
                parentById.put(id, parentId);
            }
        }

        // Create node shapes
        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, nodeModels.get(id));
            applyHintBounds(shape, n, 60, 80, 300, 200);
            shapeById.put(id, shape);
        }

        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String parentId = SimpleJson.str(n, "parent_id", "");
            if (!parentId.isEmpty() && shapeById.containsKey(parentId) && shapeById.containsKey(id)) {
                shapeById.get(parentId).addChild(shapeById.get(id));
            }
        }

        // Artifacts
        for (Map<String, Object> a : artifacts) {
            String id = SimpleJson.str(a, "id", SimpleJson.str(a, "name", ""));
            String name = SimpleJson.str(a, "name", "artifact");
            String hostId = SimpleJson.str(a, "host_id", "");

            IArtifact art = factory.createArtifact();
            art.setName(name);
            String fn = SimpleJson.str(a, "file_name", "");
            if (!fn.isEmpty()) art.setFileName(fn);
            setDoc(art, SimpleJson.str(a, "description", ""));

            if (!hostId.isEmpty() && nodeModels.containsKey(hostId)) {
                nodeModels.get(hostId).addChild(art);
            }
            modelById.put(id, art);

            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, art);
            applyHintBounds(shape, a, 100, 140, 190, 44);
            fitLeafShape(shape);
            shapeById.put(id, shape);

            if (!hostId.isEmpty() && shapeById.containsKey(hostId)) {
                shapeById.get(hostId).addChild(shape);
                parentById.put(id, hostId);
            }
        }

        fixContainerZOrder(shapeById, parentById);

        // Relations (CommunicationPath & Deployment)
        for (Map<String, Object> r : relations) {
            String srcId = SimpleJson.str(r, "source_id", "");
            String tgtId = SimpleJson.str(r, "target_id", "");
            String rType = SimpleJson.str(r, "type", "CommunicationPath");
            String label = SimpleJson.str(r, "protocol", SimpleJson.str(r, "name", ""));

            IModelElement srcM = modelById.get(srcId);
            IModelElement tgtM = modelById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            if ("Deployment".equalsIgnoreCase(rType)) {
                IDeployment dep = factory.createDeployment();
                dep.setFrom(srcM);
                dep.setTo(tgtM);
                IDiagramElement conn = dm.createConnector(diagram, dep, srcS, tgtS, null);
                styleConnector(conn, connStyle, "", false);
            } else {
                IAssociation comm = factory.createAssociation();
                comm.setFrom(srcM);
                comm.setTo(tgtM);
                if (!label.isEmpty()) comm.setName(label);
                IDiagramElement conn = dm.createConnector(diagram, comm, srcS, tgtS, null);
                styleConnector(conn, connStyle, label, false);
            }
        }

        return true;
    }

    // ---------------------------------------------------------
    // 7. UML Component Diagram
    // ---------------------------------------------------------
    private static boolean renderComponentDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> components = SimpleJson.listOfMaps(spec, "components");
        List<Map<String, Object>> relations = SimpleJson.listOfMaps(spec, "relations");

        boolean hasNesting = false;
        Map<String, IModelElement> compModels = new LinkedHashMap<String, IModelElement>();
        java.util.Set<String> interfaceIds = new java.util.HashSet<String>();

        // Pass 1: create non-interface models (Component Interfaces are created natively via SHAPE_TYPE_COMPONENT_INTERFACE in Pass 3)
        for (Map<String, Object> c : components) {
            String id = SimpleJson.str(c, "id", SimpleJson.str(c, "name", ""));
            String name = SimpleJson.str(c, "name", "Component");
            String cType = SimpleJson.str(c, "component_type", "Component");
            String stereo = SimpleJson.str(c, "stereotype", "");

            if ("Interface".equalsIgnoreCase(cType)) {
                interfaceIds.add(id);
                continue;
            }
            IModelElement model;
            if ("Package".equalsIgnoreCase(cType)) {
                IPackage pkg = createUniquePackage(factory, name);
                model = pkg;
            } else {
                IComponent comp = factory.createComponent();
                comp.setName(name);
                if (!stereo.isEmpty()) {
                    comp.addStereotype(stereo);
                }
                for (String portName : SimpleJson.listOfStrings(c, "ports")) {
                    if (!portName.trim().isEmpty()) {
                        IPort port = comp.createPort();
                        port.setName(portName.trim());
                    }
                }
                model = comp;
            }
            setDoc(model, SimpleJson.str(c, "description", ""));
            compModels.put(id, model);
            modelById.put(id, model);
        }

        // Pass 2: wire parent-child model hierarchy
        for (Map<String, Object> c : components) {
            String id = SimpleJson.str(c, "id", SimpleJson.str(c, "name", ""));
            String parentId = SimpleJson.str(c, "parent_id", "");
            if (!parentId.isEmpty() && compModels.containsKey(parentId) && compModels.containsKey(id)) {
                compModels.get(parentId).addChild(compModels.get(id));
                parentById.put(id, parentId);
                hasNesting = true;
            }
        }

        // Pass 3: create shapes
        List<Map<String, Object>> containerSpecs = new ArrayList<Map<String, Object>>();
        List<Map<String, Object>> leafSpecs = new ArrayList<Map<String, Object>>();
        for (Map<String, Object> c : components) {
            String id = SimpleJson.str(c, "id", SimpleJson.str(c, "name", ""));
            String name = SimpleJson.str(c, "name", "Component");
            boolean isIface = interfaceIds.contains(id);

            if (isIface) {
                IClass ifaceModel = factory.createClass();
                setUniqueModelName(ifaceModel, name);
                ifaceModel.addStereotype("Interface");
                setDoc(ifaceModel, SimpleJson.str(c, "description", ""));
                compModels.put(id, ifaceModel);
                modelById.put(id, ifaceModel);

                IDiagramElement rawElem = null;
                try {
                    rawElem = dm.createDiagramElement(diagram, IShapeTypeConstants.SHAPE_TYPE_STRUCTURED_INTERFACE);
                } catch (Throwable ignored) {}
                if (!(rawElem instanceof IShapeUIModel)) {
                    rawElem = dm.createDiagramElement(diagram, ifaceModel);
                }
                if (!(rawElem instanceof IShapeUIModel)) continue;
                IShapeUIModel shape = (IShapeUIModel) rawElem;
                try {
                    shape.setModelElement(ifaceModel);
                    if (shape instanceof IStructuredInterfaceUIModel) {
                        ((IStructuredInterfaceUIModel) shape).setDisplayOption(IStructuredInterfaceUIModel.DO_INTERFACE);
                    } else if (shape instanceof IClassUIModel) {
                        ((IClassUIModel) shape).setInterfaceBall(true);
                    }
                } catch (Throwable ignored) {}
                int ix = SimpleJson.num(c, "x", 80);
                int iy = SimpleJson.num(c, "y", 180);
                shape.setBounds(ix, iy, 20, 20);
                try {
                    ICaptionUIModel cap = shape.getCaptionUIModel();
                    if (cap != null) {
                        cap.setSide(ICaptionUIModel.SIDE_SOUTH);
                    }
                    shape.resetCaption();
                    shape.setRequestResetCaption(true);
                    shape.setRequestResetCaptionSize(true);
                } catch (Throwable ignored) {}
                leafSpecs.add(c);
                shapeById.put(id, shape);
                continue;
            }

            IModelElement m = compModels.get(id);
            IDiagramElement rawElem = (m != null) ? dm.createDiagramElement(diagram, m) : null;
            if (!(rawElem instanceof IShapeUIModel)) {
                continue;
            }
            IShapeUIModel shape = (IShapeUIModel) rawElem;
            applyHintBounds(shape, c, 80, 80, 170, 56);
            boolean isParent = false;
            for (Map<String, Object> other : components) {
                if (id.equals(SimpleJson.str(other, "parent_id", ""))) {
                    isParent = true;
                    break;
                }
            }
            if (!isParent) {
                fitLeafShape(shape);
                leafSpecs.add(c);
            } else {
                containerSpecs.add(c);
            }
            shapeById.put(id, shape);
        }

        // Pass 4: attach nested child shapes, refit containers tightly, and enforce Z-order
        for (Map<String, Object> c : components) {
            String id = SimpleJson.str(c, "id", SimpleJson.str(c, "name", ""));
            String parentId = SimpleJson.str(c, "parent_id", "");
            if (!parentId.isEmpty() && shapeById.containsKey(parentId) && shapeById.containsKey(id)) {
                shapeById.get(parentId).addChild(shapeById.get(id));
            }
        }
        if (!containerSpecs.isEmpty()) {
            refitContainers(containerSpecs, leafSpecs, shapeById, "parent_id", 48, 22, 18);
            fixContainerZOrder(shapeById, parentById);
        }

        // Pass 5: relations
        // - Usage (<<use>>) to a Component Interface turns the circle into a half-circle Socket "(" (Required Interface)
        // - Dependency (..>) to a Component Interface draws a dashed arrow into the Socket without reverting it to a full ball
        // - Realization (..|>) draws a full Provided Interface Ball "O"
        for (Map<String, Object> r : relations) {
            String srcId = SimpleJson.str(r, "source_id", "");
            String tgtId = SimpleJson.str(r, "target_id", "");
            String rType = SimpleJson.str(r, "type", "Dependency");
            String rName = SimpleJson.str(r, "name", "");

            IModelElement srcM = modelById.get(srcId);
            IModelElement tgtM = modelById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            boolean targetIsIface = interfaceIds.contains(tgtId);

            if ("Realization".equalsIgnoreCase(rType)) {
                IRealization real = factory.createRealization();
                real.setFrom(tgtM);
                real.setTo(srcM);
                IDiagramElement conn = dm.createConnector(diagram, real, tgtS, srcS, null);
                styleConnector(conn, connStyle, rName, false);
            } else if ("Usage".equalsIgnoreCase(rType)) {
                IUsage usage = factory.createUsage();
                usage.setFrom(srcM);
                usage.setTo(tgtM);
                if (!rName.isEmpty()) usage.setName(rName);
                IDiagramElement conn = dm.createConnector(diagram, usage, srcS, tgtS, null);
                String lbl = targetIsIface ? rName : (rName.isEmpty() ? "<<use>>" : rName);
                styleConnector(conn, connStyle, lbl, false);
            } else if ("Association".equalsIgnoreCase(rType)) {
                IAssociation assoc = factory.createAssociation();
                assoc.setFrom(srcM);
                assoc.setTo(tgtM);
                if (!rName.isEmpty()) assoc.setName(rName);
                IDiagramElement conn = dm.createConnector(diagram, assoc, srcS, tgtS, null);
                styleConnector(conn, connStyle, rName, false);
            } else {
                IDependency dep = factory.createDependency();
                dep.setFrom(srcM);
                dep.setTo(tgtM);
                if (!rName.isEmpty()) dep.setName(rName);
                IDiagramElement conn = dm.createConnector(diagram, dep, srcS, tgtS, null);
                styleConnector(conn, connStyle, rName, false);
            }
        }

        return hasNesting;
    }

    // ---------------------------------------------------------
    // 8. UML Sequence Diagram
    // ---------------------------------------------------------
    private static void renderSequenceDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        if (diagram instanceof IInteractionDiagramUIModel) {
            IInteractionDiagramUIModel seqDiag = (IInteractionDiagramUIModel) diagram;
            try {
                seqDiag.setAutoExtendActivations(true);
                seqDiag.setShowSequenceNumbers(true);
                seqDiag.setShowActivations(true);
            } catch (Throwable ignored) {}
        }

        List<Map<String, Object>> lifelines = SimpleJson.listOfMaps(spec, "lifelines");
        List<Map<String, Object>> fragments = SimpleJson.listOfMaps(spec, "fragments");
        List<Map<String, Object>> messages = SimpleJson.listOfMaps(spec, "messages");

        Map<String, IModelElement> lfModelById = new LinkedHashMap<String, IModelElement>();
        Map<String, IShapeUIModel> lfShapeById = new LinkedHashMap<String, IShapeUIModel>();
        Map<String, Integer> lfCenterX = new LinkedHashMap<String, Integer>();

        int totalHeight = Math.max(420, 160 + messages.size() * 64 + fragments.size() * 70);
        int currX = 90;
        int colSpacing = 230;

        for (Map<String, Object> lf : lifelines) {
            String id = SimpleJson.str(lf, "id", SimpleJson.str(lf, "name", ""));
            String name = SimpleJson.str(lf, "name", "Participant");
            String lfType = SimpleJson.str(lf, "type", "Lifeline");

            IModelElement model;
            int w;
            if ("Actor".equalsIgnoreCase(lfType)) {
                IInteractionActor act = factory.createInteractionActor();
                act.setName(name);
                model = act;
                w = 60;
            } else {
                IInteractionLifeLine line = factory.createInteractionLifeLine();
                line.setName(name);
                model = line;
                w = Math.max(130, name.length() * 9 + 34);
            }
            setDoc(model, SimpleJson.str(lf, "description", ""));
            lfModelById.put(id, model);

            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, model);
            shape.setBounds(currX, 50, w, totalHeight);
            lfShapeById.put(id, shape);
            lfCenterX.put(id, Integer.valueOf(currX + w / 2));
            currX += Math.max(colSpacing, w + 90);
        }

        // Create Combined Fragments & Operands
        Map<String, ICombinedFragment> fragById = new LinkedHashMap<String, ICombinedFragment>();
        Map<String, List<IInteractionOperand>> operandsByFragId = new LinkedHashMap<String, List<IInteractionOperand>>();
        Map<String, Integer> fragMinY = new LinkedHashMap<String, Integer>();
        Map<String, Integer> fragMaxY = new LinkedHashMap<String, Integer>();
        Map<String, Integer> fragMinX = new LinkedHashMap<String, Integer>();
        Map<String, Integer> fragMaxX = new LinkedHashMap<String, Integer>();

        for (Map<String, Object> f : fragments) {
            String fid = SimpleJson.str(f, "id", "");
            String op = SimpleJson.str(f, "operator", "alt");
            ICombinedFragment cf = factory.createCombinedFragment();
            cf.setInteractionOperator(op);

            List<IInteractionOperand> ops = new ArrayList<IInteractionOperand>();
            for (Map<String, Object> o : SimpleJson.listOfMaps(f, "operands")) {
                IInteractionOperand operand = cf.createInteractionOperand();
                String guard = SimpleJson.str(o, "guard", "");
                if (!guard.isEmpty()) {
                    try {
                        IInteractionConstraint ic = factory.createInteractionConstraint();
                        ic.setConstraint(guard.replace("[", "").replace("]", "").trim());
                        operand.setGuard(ic);
                    } catch (Throwable ignored) {}
                }
                ops.add(operand);
            }
            fragById.put(fid, cf);
            operandsByFragId.put(fid, ops);
        }

        // Create Messages sequentially down the timeline
        int msgY = 140;
        String lastFragId = "";
        int lastOperandIdx = -1;

        for (Map<String, Object> m : messages) {
            String srcId = SimpleJson.str(m, "source_id", "");
            String tgtId = SimpleJson.str(m, "target_id", "");
            String label = SimpleJson.str(m, "name", "");
            String kind = SimpleJson.str(m, "kind", "Call");
            String fragId = SimpleJson.str(m, "fragment_id", "");
            int opIdx = SimpleJson.num(m, "operand_index", 0);

            IModelElement srcM = lfModelById.get(srcId);
            IModelElement tgtM = lfModelById.get(tgtId);
            IShapeUIModel srcS = lfShapeById.get(srcId);
            IShapeUIModel tgtS = lfShapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            if (!fragId.isEmpty() && (!fragId.equals(lastFragId) || opIdx != lastOperandIdx)) {
                msgY += 32; // extra room for fragment header or operand guard line
            }
            lastFragId = fragId;
            lastOperandIdx = opIdx;

            IMessage msg = factory.createMessage();
            msg.setName(label);
            msg.setFrom(srcM);
            msg.setTo(tgtM);

            if ("Return".equalsIgnoreCase(kind)) {
                try { msg.setActionType(factory.createActionTypeReturn()); } catch (Throwable ignored) {}
            } else if ("Create".equalsIgnoreCase(kind)) {
                try { msg.setActionType(factory.createActionTypeCreate()); } catch (Throwable ignored) {}
            } else if ("Destroy".equalsIgnoreCase(kind)) {
                try { msg.setActionType(factory.createActionTypeDestroy()); } catch (Throwable ignored) {}
            } else if ("Async".equalsIgnoreCase(kind)) {
                try {
                    msg.setActionType(factory.createActionTypeSend());
                    msg.setAsynchronous(true);
                } catch (Throwable ignored) {}
            } else if ("Self".equalsIgnoreCase(kind) || srcId.equals(tgtId)) {
                try { msg.setType(IMessage.TYPE_SELF_MESSAGE); } catch (Throwable ignored) {}
            } else {
                try { msg.setActionType(factory.createActionTypeCall()); } catch (Throwable ignored) {}
            }

            if (!fragId.isEmpty() && operandsByFragId.containsKey(fragId)) {
                List<IInteractionOperand> ops = operandsByFragId.get(fragId);
                if (opIdx >= 0 && opIdx < ops.size()) {
                    try { ops.get(opIdx).addMessage(msg); } catch (Throwable ignored) {}
                }
                int sx = lfCenterX.get(srcId).intValue();
                int tx = lfCenterX.get(tgtId).intValue();
                int loX = Math.min(sx, tx) - 40;
                int hiX = Math.max(sx, tx) + 40;
                fragMinX.put(fragId, Integer.valueOf(fragMinX.containsKey(fragId) ? Math.min(fragMinX.get(fragId).intValue(), loX) : loX));
                fragMaxX.put(fragId, Integer.valueOf(fragMaxX.containsKey(fragId) ? Math.max(fragMaxX.get(fragId).intValue(), hiX) : hiX));
                fragMinY.put(fragId, Integer.valueOf(fragMinY.containsKey(fragId) ? Math.min(fragMinY.get(fragId).intValue(), msgY - 40) : (msgY - 40)));
                fragMaxY.put(fragId, Integer.valueOf(fragMaxY.containsKey(fragId) ? Math.max(fragMaxY.get(fragId).intValue(), msgY + 35) : (msgY + 35)));
            }

            int sx = lfCenterX.get(srcId).intValue();
            int tx = lfCenterX.get(tgtId).intValue();
            Point[] pts;
            if (srcId.equals(tgtId)) {
                pts = new Point[]{new Point(sx, msgY), new Point(sx + 48, msgY), new Point(sx + 48, msgY + 26), new Point(sx, msgY + 26)};
                msgY += 30;
            } else {
                pts = new Point[]{new Point(sx, msgY), new Point(tx, msgY)};
            }
            dm.createConnector(diagram, msg, srcS, tgtS, pts);
            msgY += 56;
        }

        // Place Combined Fragment frames enclosing their messages
        for (Map.Entry<String, ICombinedFragment> entry : fragById.entrySet()) {
            String fid = entry.getKey();
            IShapeUIModel cfShape = (IShapeUIModel) dm.createDiagramElement(diagram, entry.getValue());
            int fx = fragMinX.containsKey(fid) ? Math.max(30, fragMinX.get(fid).intValue()) : 80;
            int fy = fragMinY.containsKey(fid) ? fragMinY.get(fid).intValue() : 200;
            int fw = fragMaxX.containsKey(fid) ? Math.max(260, fragMaxX.get(fid).intValue() - fx) : 420;
            int fh = fragMaxY.containsKey(fid) ? Math.max(120, fragMaxY.get(fid).intValue() - fy) : 140;
            cfShape.setBounds(fx, fy, fw, fh);
        }
    }

    // ---------------------------------------------------------
    // Universal Notes & Anchors
    // ---------------------------------------------------------
    private static void renderNotes(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> notes = SimpleJson.listOfMaps(spec, "notes");
        int unattachedIdx = 0;

        for (Map<String, Object> n : notes) {
            String text = SimpleJson.str(n, "text", "");
            if (text.isEmpty()) continue;
            String targetId = SimpleJson.str(n, "target_id", "");

            INOTE note = factory.createNOTE();
            note.setDescription(text);

            IShapeUIModel noteShape = (IShapeUIModel) dm.createDiagramElement(diagram, note);
            if (n.containsKey("x") && n.containsKey("y")) {
                applyHintBounds(noteShape, n, 60, 60, 220, 75);
            } else {
                noteShape.setBounds(60 + unattachedIdx * 240, 20, 220, 75);
                unattachedIdx++;
            }
            fitLeafShape(noteShape);

            if (!targetId.isEmpty() && modelById.containsKey(targetId) && shapeById.containsKey(targetId)) {
                IAnchor anchor = factory.createAnchor();
                anchor.setFrom(note);
                anchor.setTo(modelById.get(targetId));
                IDiagramElement conn = dm.createConnector(diagram, anchor, noteShape, shapeById.get(targetId), null);
                styleConnector(conn, IConnectorUIModel.CS_OBLIQUE, "", false);
            }
        }
    }

    // ---------------------------------------------------------
    // Layout, Sizing, and Connector Styling Helpers
    // ---------------------------------------------------------
    private static void applyHintBounds(IShapeUIModel shape, Map<String, Object> spec, int defX, int defY, int defW, int defH) {
        if (shape == null) return;
        int x = SimpleJson.num(spec, "x", defX);
        int y = SimpleJson.num(spec, "y", defY);
        int w = Math.max(20, SimpleJson.num(spec, "w", defW));
        int h = Math.max(10, SimpleJson.num(spec, "h", defH));
        shape.setBounds(x, y, w, h);
    }

    private static void fitLeafShape(IShapeUIModel shape) {
        if (shape == null) return;
        try {
            shape.setRequestResetCaption(true);
            shape.setRequestResetCaptionSize(true);
            shape.setRequestFitSize(true);
            shape.fitSize();
        } catch (Throwable ignored) {}
    }

    private static void setUniqueModelName(IModelElement elem, String name) {
        if (elem == null || name == null || name.isEmpty()) return;
        elem.setName(name);
        if (!name.equals(elem.getName())) {
            try {
                IProject proj = ApplicationManager.instance().getProjectManager().getProject();
                if (proj != null) {
                    IModelElement[] existing = proj.toModelElementArray(elem.getModelType());
                    if (existing != null) {
                        for (IModelElement el : existing) {
                            if (el != elem && name.equals(el.getName()) && el.getParent() == null) {
                                IDiagramElement[] views = el.getDiagramElements();
                                if (views == null || views.length == 0) {
                                    el.delete();
                                    elem.setName(name);
                                    break;
                                }
                            }
                        }
                    }
                }
            } catch (Throwable ignored) {}
        }
    }

    private static IPackage createUniquePackage(IModelElementFactory factory, String name) {
        IPackage pkg = factory.createPackage();
        pkg.setName(name);
        // If VP silently rejects a duplicate root package name from a previous render, reuse or force unique display
        if (name != null && !name.isEmpty() && !name.equals(pkg.getName())) {
            try {
                IProject proj = ApplicationManager.instance().getProjectManager().getProject();
                if (proj != null) {
                    IModelElement[] existing = proj.toModelElementArray(IModelElementFactory.MODEL_TYPE_PACKAGE);
                    if (existing != null) {
                        for (IModelElement el : existing) {
                            if (el instanceof IPackage && el != pkg && name.equals(el.getName()) && el.getParent() == null) {
                                // Only delete stale empty/unreferenced duplicates or reuse cleanly
                                IDiagramElement[] views = el.getDiagramElements();
                                if (views == null || views.length == 0) {
                                    el.delete();
                                    pkg.setName(name);
                                    break;
                                }
                            }
                        }
                    }
                }
            } catch (Throwable ignored) {}
        }
        return pkg;
    }

    private static void fixContainerZOrder(Map<String, IShapeUIModel> shapeById, Map<String, String> parentById) {
        if (shapeById == null || shapeById.isEmpty()) return;
        Map<String, Integer> depthMap = new LinkedHashMap<String, Integer>();
        int maxDepth = 0;
        for (String id : shapeById.keySet()) {
            int d = 0;
            String curr = id;
            java.util.Set<String> seen = new java.util.HashSet<String>();
            while (curr != null && parentById.containsKey(curr) && !seen.contains(curr)) {
                seen.add(curr);
                curr = parentById.get(curr);
                d++;
            }
            depthMap.put(id, Integer.valueOf(d));
            if (d > maxDepth) maxDepth = d;
        }
        // Bring shapes to front in strictly ascending nesting depth (roots first -> sub-containers -> leaves on top)
        for (int level = 0; level <= maxDepth; level++) {
            for (Map.Entry<String, Integer> entry : depthMap.entrySet()) {
                if (entry.getValue().intValue() == level) {
                    IShapeUIModel s = shapeById.get(entry.getKey());
                    if (s != null) {
                        try {
                            s.bringToFront();
                        } catch (Throwable ignored) {}
                    }
                }
            }
        }
    }

    private static void refitContainers(
            List<Map<String, Object>> containers,
            List<Map<String, Object>> children,
            Map<String, IShapeUIModel> shapeById,
            String parentKey,
            int headerH,
            int padX,
            int padY
    ) {
        // Compute container nesting depth so innermost sub-packages always refit BEFORE their outer parents
        Map<String, String> cParent = new LinkedHashMap<String, String>();
        for (Map<String, Object> c : containers) {
            String cid = SimpleJson.str(c, "id", SimpleJson.str(c, "name", ""));
            String pid = SimpleJson.str(c, "parent_id", "");
            if (!pid.isEmpty()) cParent.put(cid, pid);
        }
        List<Map<String, Object>> ordered = new ArrayList<Map<String, Object>>(containers);
        java.util.Collections.sort(ordered, new java.util.Comparator<Map<String, Object>>() {
            private int depthOf(Map<String, Object> m) {
                int d = 0;
                String curr = SimpleJson.str(m, "id", SimpleJson.str(m, "name", ""));
                java.util.Set<String> seen = new java.util.HashSet<String>();
                while (cParent.containsKey(curr) && !seen.contains(curr)) {
                    seen.add(curr);
                    curr = cParent.get(curr);
                    d++;
                }
                return d;
            }
            @Override
            public int compare(Map<String, Object> a, Map<String, Object> b) {
                return Integer.compare(depthOf(b), depthOf(a)); // deepest first
            }
        });

        for (Map<String, Object> c : ordered) {
            String cid = SimpleJson.str(c, "id", SimpleJson.str(c, "name", ""));
            IShapeUIModel cShape = shapeById.get(cid);
            if (cShape == null) continue;

            int minX = Integer.MAX_VALUE, minY = Integer.MAX_VALUE;
            int maxX = Integer.MIN_VALUE, maxY = Integer.MIN_VALUE;
            boolean found = false;

            for (Map<String, Object> ch : children) {
                if (cid.equals(SimpleJson.str(ch, parentKey, ""))) {
                    IShapeUIModel s = shapeById.get(SimpleJson.str(ch, "id", SimpleJson.str(ch, "name", "")));
                    if (s != null) {
                        minX = Math.min(minX, s.getX());
                        minY = Math.min(minY, s.getY());
                        maxX = Math.max(maxX, s.getX() + s.getWidth());
                        maxY = Math.max(maxY, s.getY() + s.getHeight());
                        found = true;
                    }
                }
            }
            for (Map<String, Object> sub : containers) {
                if (cid.equals(SimpleJson.str(sub, "parent_id", ""))) {
                    IShapeUIModel s = shapeById.get(SimpleJson.str(sub, "id", SimpleJson.str(sub, "name", "")));
                    if (s != null) {
                        minX = Math.min(minX, s.getX());
                        minY = Math.min(minY, s.getY());
                        maxX = Math.max(maxX, s.getX() + s.getWidth());
                        maxY = Math.max(maxY, s.getY() + s.getHeight());
                        found = true;
                    }
                }
            }
            if (found) {
                cShape.setBounds(
                        Math.max(20, minX - padX),
                        Math.max(20, minY - headerH - padY),
                        (maxX - minX) + 2 * padX,
                        (maxY - minY) + headerH + 2 * padY
                );
            }
        }
    }

    private static void styleConnector(IDiagramElement elem, int connStyle, String label, boolean showMult) {
        if (!(elem instanceof IConnectorUIModel)) return;
        IConnectorUIModel conn = (IConnectorUIModel) elem;
        try {
            conn.setConnectorStyle(connStyle);
            conn.setConnectorLineJumps(IConnectorUIModel.CLJ_ARC);
            if (label != null && !label.trim().isEmpty()) {
                conn.setShowConnectorName(IDiagramUIModel.SHOW_CONNECTOR_NAME_YES);
            } else {
                conn.setShowConnectorName(IDiagramUIModel.SHOW_CONNECTOR_NAME_NO);
            }
            conn.setRequestResetCaption(true);
            conn.setRequestResetCaptionSize(true);
        } catch (Throwable ignored) {}

        if (elem instanceof IAssociationUIModel) {
            IAssociationUIModel assocUi = (IAssociationUIModel) elem;
            try {
                assocUi.setShowFromRoleName(false);
                assocUi.setShowToRoleName(false);
                assocUi.setShowFromMultiplicity(showMult);
                assocUi.setShowToMultiplicity(showMult);
            } catch (Throwable ignored) {}
        }
    }

    private static void applyConnectorStyleToDiagram(IDiagramUIModel diagram, int connStyle) {
        try {
            diagram.setConnectorStyle(connStyle);
            IDiagramElement[] elems = diagram.toDiagramElementArray();
            if (elems != null) {
                for (IDiagramElement el : elems) {
                    if (el instanceof IConnectorUIModel) {
                        ((IConnectorUIModel) el).setConnectorStyle(connStyle);
                        ((IConnectorUIModel) el).setConnectorLineJumps(IConnectorUIModel.CLJ_ARC);
                    }
                }
            }
        } catch (Throwable ignored) {}
    }

    private static void applyNativeLayout(
            DiagramManager dm,
            IDiagramUIModel diagram,
            String diagramType,
            String layoutMode,
            String connectorStyle,
            boolean hasContainerNesting
    ) {
        String mode = (layoutMode != null ? layoutMode.trim().toLowerCase() : "auto");
        if ("none".equals(mode) || "SequenceDiagram".equalsIgnoreCase(diagramType)) {
            return;
        }

        boolean wantOrthogonalRoute = (connectorStyle == null)
                || connectorStyle.toLowerCase().contains("rectilinear")
                || connectorStyle.toLowerCase().contains("orthogonal")
                || "rounded".equalsIgnoreCase(connectorStyle);

        try {
            if ("hierarchical".equals(mode)) {
                runHierarchicalLayout(dm, diagram, "StateDiagram".equalsIgnoreCase(diagramType));
            } else if ("orthogonal".equals(mode)) {
                runOrthogonalLayout(dm, diagram, 30);
            } else if ("tree".equals(mode)) {
                dm.layout(diagram, DiagramManager.LAYOUT_DIRECTED_TREE);
            } else if ("organic".equals(mode)) {
                dm.layout(diagram, DiagramManager.LAYOUT_SMART_ORGANIC_LAYOUT);
            } else if ("route_only".equals(mode)) {
                // Keep hint coordinates, only route edges & labels
            } else {
                // Smart 'auto' mode tailored to each diagram type
                if ("ERDiagram".equalsIgnoreCase(diagramType)) {
                    runOrthogonalLayout(dm, diagram, 35);
                } else if ("ClassDiagram".equalsIgnoreCase(diagramType) && !hasContainerNesting) {
                    runHierarchicalLayout(dm, diagram, false);
                } else if ("StateDiagram".equalsIgnoreCase(diagramType)) {
                    runHierarchicalLayout(dm, diagram, true);
                } else if ("ActivityDiagram".equalsIgnoreCase(diagramType) && !hasContainerNesting) {
                    runHierarchicalLayout(dm, diagram, false);
                } else if ("ComponentDiagram".equalsIgnoreCase(diagramType) && !hasContainerNesting) {
                    runHierarchicalLayout(dm, diagram, true);
                }
                // UseCase (with System Boundary), Swimlane Activity, Nested Package Class, and Deployment
                // preserve their structured tier/container coordinates and receive native edge + label routing below.
            }

            // Route connectors cleanly around shapes (avoiding overlaps and minimizing crossings)
            if (wantOrthogonalRoute && !"UseCaseDiagram".equalsIgnoreCase(diagramType)) {
                runOrthogonalEdgeRouter(dm, diagram);
            }

            // Run VP's native label layout so connector captions never overlap each other or boxes
            try {
                dm.layout(diagram, DiagramManager.LAYOUT_LABEL);
            } catch (Throwable ignored) {}

        } catch (Throwable ex) {
            System.err.println("[MCP Plugin] Layout warning: " + ex.getMessage());
        }
    }

    /**
     * Configure VP's Hierarchical LayoutOption via reflection (version-safe across VP 14-18+,
     * also works when openapi.jar strips InnerClasses metadata), falling back to LAYOUT_HIERARCHIC.
     */
    private static void runHierarchicalLayout(DiagramManager dm, IDiagramUIModel diagram, boolean leftToRight) {
        try {
            Object opt = dm.getClass().getMethod("createHierarchicalLayoutOption").invoke(dm);
            if (opt instanceof LayoutOption) {
                invokeSetter(opt, "setMinimumLayerDistance", int.class, Integer.valueOf(leftToRight ? 110 : 90));
                invokeSetter(opt, "setMinimumShapeDistance", int.class, Integer.valueOf(leftToRight ? 70 : 60));
                invokeSetter(opt, "setMinimumConnectorDistance", int.class, Integer.valueOf(25));
                Object orient = getStaticField("com.vp.plugin.diagram.LayoutOption$Orientation", leftToRight ? "LeftToRight" : "TopToBottom");
                if (orient != null) {
                    invokeSetter(opt, "setOrientation", orient.getClass(), orient);
                }
                Object connStyle = getStaticField("com.vp.plugin.diagram.LayoutOption$ConnectorStyle", "Orthogonal");
                if (connStyle != null) {
                    invokeSetter(opt, "setConnectorStyle", connStyle.getClass(), connStyle);
                }
                dm.openAndLayoutDiagram(diagram, (LayoutOption) opt);
                return;
            }
        } catch (Throwable ignored) {}
        dm.layout(diagram, DiagramManager.LAYOUT_HIERARCHIC);
    }

    private static void runOrthogonalLayout(DiagramManager dm, IDiagramUIModel diagram, int gridSize) {
        try {
            Object opt = dm.getClass().getMethod("createOrthogonalLayoutOption").invoke(dm);
            if (opt instanceof LayoutOption) {
                invokeSetter(opt, "setLayoutGridSize", int.class, Integer.valueOf(gridSize));
                dm.openAndLayoutDiagram(diagram, (LayoutOption) opt);
                return;
            }
        } catch (Throwable ignored) {}
        dm.layout(diagram, DiagramManager.LAYOUT_ORTHOGONAL);
    }

    private static void runOrthogonalEdgeRouter(DiagramManager dm, IDiagramUIModel diagram) {
        try {
            Object router = dm.getClass().getMethod("createOrthogonalEdgeRouterLayoutOption").invoke(dm);
            if (router instanceof LayoutOption) {
                invokeSetter(router, "setLocalCrossingMinimization", boolean.class, Boolean.TRUE);
                invokeSetter(router, "setMinimumDistance", int.class, Integer.valueOf(20));
                invokeSetter(router, "setMinimumDistanceToNode", int.class, Integer.valueOf(20));
                Object style = getStaticField("com.vp.plugin.diagram.LayoutOption$RoutingStyle", "PreferMiddle");
                if (style != null) {
                    invokeSetter(router, "setRoutingStyle", style.getClass(), style);
                }
                dm.openAndLayoutDiagram(diagram, (LayoutOption) router);
                return;
            }
        } catch (Throwable ignored) {}
        try {
            dm.layout(diagram, DiagramManager.LAYOUT_ROUTE_CONNECTORS_ORTHOGONAL);
        } catch (Throwable ignored) {}
    }

    private static void invokeSetter(Object target, String methodName, Class<?> paramType, Object value) {
        try {
            target.getClass().getMethod(methodName, paramType).invoke(target, value);
        } catch (Throwable ignored) {}
    }

    private static Object getStaticField(String className, String fieldName) {
        try {
            Class<?> cls = Class.forName(className);
            return cls.getField(fieldName).get(null);
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static void setDoc(IModelElement elem, String doc) {
        if (elem == null || doc == null || doc.trim().isEmpty()) return;
        try {
            elem.setDocumentation(doc.trim());
        } catch (Throwable ignored) {}
    }
}
