package com.mcp.visualparadigm;

import com.vp.plugin.DiagramManager;
import com.vp.plugin.diagram.IConnectorUIModel;
import com.vp.plugin.diagram.IDiagramElement;
import com.vp.plugin.diagram.IDiagramUIModel;
import com.vp.plugin.diagram.IShapeUIModel;
import com.vp.plugin.diagram.shape.IBPPoolUIModel;
import com.vp.plugin.model.IArchiMateAccess;
import com.vp.plugin.model.IArchiMateAssociation;
import com.vp.plugin.model.IArchiMateInfluence;
import com.vp.plugin.model.IBPAssociation;
import com.vp.plugin.model.IBPCallActivity;
import com.vp.plugin.model.IBPDataAssociation;
import com.vp.plugin.model.IBPDataObject;
import com.vp.plugin.model.IBPDataStore;
import com.vp.plugin.model.IBPEndEvent;
import com.vp.plugin.model.IBPGateway;
import com.vp.plugin.model.IBPGroup;
import com.vp.plugin.model.IBPIntermediateEvent;
import com.vp.plugin.model.IBPLane;
import com.vp.plugin.model.IBPMessageFlow;
import com.vp.plugin.model.IBPPool;
import com.vp.plugin.model.IBPSequenceFlow;
import com.vp.plugin.model.IBPStartEvent;
import com.vp.plugin.model.IBPSubProcess;
import com.vp.plugin.model.IBPTask;
import com.vp.plugin.model.IBPTextAnnotation;
import com.vp.plugin.model.IBusinessRule;
import com.vp.plugin.model.IDMBusinessDecision;
import com.vp.plugin.model.IDMCondition;
import com.vp.plugin.model.IDMConclusionValue;
import com.vp.plugin.model.IDMDecisionRuleFamilyRelationship;
import com.vp.plugin.model.IDMInfluence;
import com.vp.plugin.model.IDMRuleFamily;
import com.vp.plugin.model.IDTBAction;
import com.vp.plugin.model.IDTBCondition;
import com.vp.plugin.model.IDTBDecisionTable;
import com.vp.plugin.model.IDTBRule;
import com.vp.plugin.model.IDTBRuleActionValue;
import com.vp.plugin.model.IDTBRuleConditionValue;
import com.vp.plugin.model.IEPCControlFlow;
import com.vp.plugin.model.IEPCInformationFlow;
import com.vp.plugin.model.IEPCOrganizationUnitAssignment;
import com.vp.plugin.model.IModelElement;
import com.vp.plugin.model.IOCLine;
import com.vp.plugin.model.IOCUnit;
import com.vp.plugin.model.IPMProcess;
import com.vp.plugin.model.IPMProcessLink;
import com.vp.plugin.model.IRelationship;
import com.vp.plugin.model.factory.IModelElementFactory;

import java.awt.Color;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Native OpenAPI renderers for the complete Business Design suite:
 * BPMN 2.0, ArchiMate 3.x (incl. Value Stream Mapping), EPC, Process Map,
 * Organization Chart, Decision Model, Decision Table, and Business Motivation Model / Rules.
 */
public final class BusinessDesignRenderer {

    private BusinessDesignRenderer() {}

    // ---------------------------------------------------------
    // 1. BPMN 2.0 (BusinessProcessDiagram)
    // ---------------------------------------------------------
    public static boolean renderBpmnDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory f = IModelElementFactory.instance();
        List<Map<String, Object>> pools = SimpleJson.listOfMaps(spec, "pools");
        List<Map<String, Object>> nodes = SimpleJson.listOfMaps(spec, "nodes");
        List<Map<String, Object>> flows = SimpleJson.listOfMaps(spec, "flows");
        if (flows.isEmpty()) flows = SimpleJson.listOfMaps(spec, "relations");

        boolean hasNesting = !pools.isEmpty();

        for (Map<String, Object> p : pools) {
            String pid = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            String pname = SimpleJson.str(p, "name", "Process");
            boolean blackBox = SimpleJson.bool(p, "black_box", false);

            IBPPool pool = f.createBPPool();
            pool.setName(pname);
            try { pool.setBlackBox(blackBox); } catch (Throwable ignored) {}
            UniversalModelEngine.applyMetadataAndProperties(pool, p, warnings);

            IShapeUIModel pShape = createShape(dm, diagram, pool,
                    SimpleJson.num(p, "x", 60), SimpleJson.num(p, "y", 60),
                    SimpleJson.num(p, "w", 1040), SimpleJson.num(p, "h", blackBox ? 90 : 240));
            if (pShape instanceof IBPPoolUIModel) {
                try {
                    ((IBPPoolUIModel) pShape).setOrientation(IBPPoolUIModel.HORIZONTAL);
                    if (blackBox) {
                        ((IBPPoolUIModel) pShape).setBlackBox(IBPPoolUIModel.BLACK_BOX_YES);
                    }
                } catch (Throwable ignored) {}
            }
            register(pid, pname, pool, pShape, modelById, shapeById);
            applyOptionalStyle(pShape, p, warnings);

            List<Map<String, Object>> lanes = SimpleJson.listOfMaps(p, "lanes");
            for (Map<String, Object> l : lanes) {
                String lid = SimpleJson.str(l, "id", SimpleJson.str(l, "name", ""));
                String lname = SimpleJson.str(l, "name", "Lane");

                IBPLane lane = pool.createBPLane();
                lane.setName(lname);
                UniversalModelEngine.applyMetadataAndProperties(lane, l, warnings);

                IShapeUIModel lShape = createShape(dm, diagram, lane,
                        SimpleJson.num(l, "x", SimpleJson.num(p, "x", 60) + 32),
                        SimpleJson.num(l, "y", SimpleJson.num(p, "y", 60)),
                        SimpleJson.num(l, "w", SimpleJson.num(p, "w", 1040) - 32),
                        SimpleJson.num(l, "h", 180));
                if (pShape != null && lShape != null) {
                    try { pShape.addChild(lShape); } catch (Throwable ignored) {}
                    parentById.put(lid, pid);
                }
                register(lid, lname, lane, lShape, modelById, shapeById);
                applyOptionalStyle(lShape, l, warnings);
            }
        }

        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String name = SimpleJson.str(n, "name", "Task");
            String kind = SimpleJson.str(n, "kind", SimpleJson.str(n, "type", "task")).toLowerCase(Locale.ROOT);
            String trigger = SimpleJson.str(n, "trigger", "none").toLowerCase(Locale.ROOT);
            String containerId = SimpleJson.str(n, "lane_id",
                    SimpleJson.str(n, "pool_id", SimpleJson.str(n, "parent_id", "")));

            IModelElement model = createBpmnNodeModel(f, kind, trigger, name);
            UniversalModelEngine.applyMetadataAndProperties(model, n, warnings);

            if (!containerId.isEmpty() && modelById.containsKey(containerId)) {
                try { modelById.get(containerId).addChild(model); } catch (Throwable ignored) {}
            }

            int defW = isEventOrGateway(kind) ? 42 : ("data_object".equals(kind) || "data_store".equals(kind) ? 58 : 140);
            int defH = isEventOrGateway(kind) ? 42 : ("data_object".equals(kind) || "data_store".equals(kind) ? 62 : 66);
            IShapeUIModel shape = createShape(dm, diagram, model,
                    SimpleJson.num(n, "x", 160), SimpleJson.num(n, "y", 120),
                    SimpleJson.num(n, "w", defW), SimpleJson.num(n, "h", defH));

            if (!containerId.isEmpty() && shapeById.containsKey(containerId) && shape != null) {
                try { shapeById.get(containerId).addChild(shape); } catch (Throwable ignored) {}
                parentById.put(id, containerId);
                hasNesting = true;
            }
            register(id, name, model, shape, modelById, shapeById);
            applyOptionalStyle(shape, n, warnings);
        }

        for (Map<String, Object> fl : flows) {
            String src = SimpleJson.str(fl, "source_id", SimpleJson.str(fl, "from", ""));
            String tgt = SimpleJson.str(fl, "target_id", SimpleJson.str(fl, "to", ""));
            String fType = SimpleJson.str(fl, "type", "sequence").toLowerCase(Locale.ROOT);
            String label = SimpleJson.str(fl, "label", SimpleJson.str(fl, "name", ""));
            String condition = SimpleJson.str(fl, "condition", "");
            boolean isDefault = SimpleJson.bool(fl, "is_default", false);

            IShapeUIModel fromShape = shapeById.get(src);
            IShapeUIModel toShape = shapeById.get(tgt);
            if (fromShape == null || toShape == null) continue;

            IModelElement fromM = fromShape.getMetaModelElement();
            IModelElement toM = toShape.getMetaModelElement();
            IRelationship rel;
            if ("message".equals(fType) || "message_flow".equals(fType) || "messageflow".equals(fType)) {
                IBPMessageFlow mf = f.createBPMessageFlow();
                if (!label.isEmpty()) mf.setName(label);
                rel = mf;
            } else if ("data".equals(fType) || "data_association".equals(fType) || "dataassociation".equals(fType)) {
                IBPDataAssociation da = f.createBPDataAssociation();
                if (!label.isEmpty()) da.setName(label);
                rel = da;
            } else if ("association".equals(fType)) {
                IBPAssociation assoc = f.createBPAssociation();
                if (!label.isEmpty()) assoc.setName(label);
                rel = assoc;
            } else {
                IBPSequenceFlow sf = f.createBPSequenceFlow();
                if (!label.isEmpty()) sf.setName(label);
                if (isDefault) {
                    sf.setConditionType(IBPSequenceFlow.CONDITION_TYPE_DEFAULT);
                } else if (!condition.isEmpty()) {
                    sf.setConditionType(IBPSequenceFlow.CONDITION_TYPE_EXPRESSION);
                    sf.setConditionExpression(condition);
                    if (label.isEmpty()) sf.setName(condition);
                }
                rel = sf;
            }
            if (fromM != null) rel.setFrom(fromM);
            if (toM != null) rel.setTo(toM);
            UniversalModelEngine.applyMetadataAndProperties(rel, fl, warnings);

            IDiagramElement cEl = dm.createConnector(diagram, rel, fromShape, toShape, null);
            styleConnector(cEl, connStyle, !label.isEmpty() || !condition.isEmpty(), fl, warnings);
        }

        return hasNesting;
    }

    private static boolean isEventOrGateway(String kind) {
        return kind.contains("event") || kind.equals("start") || kind.equals("end")
                || kind.equals("intermediate") || kind.contains("gateway")
                || kind.equals("xor") || kind.equals("and") || kind.equals("or")
                || kind.equals("event_xor") || kind.equals("complex");
    }

    private static IModelElement createBpmnNodeModel(IModelElementFactory f, String kind, String trigger, String name) {
        if ("start".equals(kind) || "start_event".equals(kind)) {
            IBPStartEvent ev = f.createBPStartEvent();
            ev.setName(name);
            IModelElement trig = createBpmnTrigger(f, trigger);
            if (trig != null) ev.setTrigger(trig);
            return ev;
        }
        if ("intermediate".equals(kind) || "intermediate_event".equals(kind)) {
            IBPIntermediateEvent ev = f.createBPIntermediateEvent();
            ev.setName(name);
            IModelElement trig = createBpmnTrigger(f, trigger);
            if (trig != null) ev.setTrigger(trig);
            return ev;
        }
        if ("end".equals(kind) || "end_event".equals(kind)) {
            IBPEndEvent ev = f.createBPEndEvent();
            ev.setName(name);
            IModelElement res = createBpmnResult(f, trigger);
            if (res != null) ev.setResult(res);
            return ev;
        }
        if ("xor".equals(kind) || "exclusive_gateway".equals(kind) || "gateway".equals(kind)) {
            IBPGateway gw = f.createBPGateway();
            gw.setName(name);
            gw.setGatewayType(f.createBPGatewayDataBasedXOR());
            return gw;
        }
        if ("and".equals(kind) || "parallel_gateway".equals(kind)) {
            IBPGateway gw = f.createBPGateway();
            gw.setName(name);
            gw.setGatewayType(f.createBPGatewayAND());
            return gw;
        }
        if ("or".equals(kind) || "inclusive_gateway".equals(kind)) {
            IBPGateway gw = f.createBPGateway();
            gw.setName(name);
            gw.setGatewayType(f.createBPGatewayOR());
            return gw;
        }
        if ("event_xor".equals(kind) || "event_gateway".equals(kind)) {
            IBPGateway gw = f.createBPGateway();
            gw.setName(name);
            gw.setGatewayType(f.createBPGatewayEventBasedXOR());
            return gw;
        }
        if ("complex".equals(kind) || "complex_gateway".equals(kind)) {
            IBPGateway gw = f.createBPGateway();
            gw.setName(name);
            gw.setGatewayType(f.createBPGatewayComplex());
            return gw;
        }
        if ("subprocess".equals(kind) || "sub_process".equals(kind) || "adhoc_subprocess".equals(kind) || "event_subprocess".equals(kind)) {
            IBPSubProcess sp = f.createBPSubProcess();
            sp.setName(name);
            if ("adhoc_subprocess".equals(kind)) {
                sp.setAdHocSubProcess(f.createBPAdHocSubProcess());
            } else if ("event_subprocess".equals(kind)) {
                sp.setTriggeredByEvent(true);
            } else {
                sp.setSubProcessType(f.createBPEmbeddedSubProcess());
            }
            return sp;
        }
        if ("call_activity".equals(kind) || "call".equals(kind)) {
            IBPCallActivity ca = f.createBPCallActivity();
            ca.setName(name);
            return ca;
        }
        if ("data_object".equals(kind)) {
            IBPDataObject dob = f.createBPDataObject();
            dob.setName(name);
            return dob;
        }
        if ("data_store".equals(kind)) {
            IBPDataStore ds = f.createBPDataStore();
            ds.setName(name);
            return ds;
        }
        if ("group".equals(kind)) {
            IBPGroup g = f.createBPGroup();
            g.setName(name);
            return g;
        }
        if ("annotation".equals(kind) || "text_annotation".equals(kind)) {
            IBPTextAnnotation ta = f.createBPTextAnnotation();
            ta.setName(name);
            ta.setText(name);
            return ta;
        }

        IBPTask task = f.createBPTask();
        task.setName(name);
        if ("user".equals(kind) || "user_task".equals(kind)) {
            task.setTaskType(f.createBPUserTask());
        } else if ("service".equals(kind) || "service_task".equals(kind)) {
            task.setTaskType(f.createBPServiceTask());
        } else if ("script".equals(kind) || "script_task".equals(kind)) {
            task.setTaskType(f.createBPScriptTask());
        } else if ("business_rule".equals(kind) || "rule".equals(kind) || "business_rule_task".equals(kind)) {
            task.setTaskType(f.createBPBusinessRuleTask());
        } else if ("send".equals(kind) || "send_task".equals(kind)) {
            task.setTaskType(f.createBPSendTask());
        } else if ("receive".equals(kind) || "receive_task".equals(kind)) {
            task.setTaskType(f.createBPReceiveTask());
        } else if ("manual".equals(kind) || "manual_task".equals(kind)) {
            task.setTaskType(f.createBPManualTask());
        }
        return task;
    }

    private static IModelElement createBpmnTrigger(IModelElementFactory f, String t) {
        if ("message".equals(t)) return f.createBPMessageTrigger();
        if ("timer".equals(t)) return f.createBPTimerTrigger();
        if ("error".equals(t)) return f.createBPErrorTrigger();
        if ("signal".equals(t)) return f.createBPSignalTrigger();
        if ("escalation".equals(t)) return f.createBPEscalationTrigger();
        if ("rule".equals(t) || "conditional".equals(t)) return f.createBPRuleTrigger();
        if ("cancel".equals(t)) return f.createBPCancelTrigger();
        if ("compensation".equals(t)) return f.createBPCompensationTrigger();
        if ("link".equals(t)) return f.createBPLinkTrigger();
        if ("multiple".equals(t)) return f.createBPMultipleTrigger();
        if ("parallel_multiple".equals(t)) return f.createBPParallelMultipleTrigger();
        return null;
    }

    private static IModelElement createBpmnResult(IModelElementFactory f, String t) {
        if ("message".equals(t)) return f.createBPMessageResult();
        if ("error".equals(t)) return f.createBPErrorResult();
        if ("signal".equals(t)) return f.createBPSignalResult();
        if ("escalation".equals(t)) return f.createBPEscalationResult();
        if ("cancel".equals(t)) return f.createBPCancelResult();
        if ("compensation".equals(t)) return f.createBPCompensationResult();
        if ("terminate".equals(t)) return f.createBPTerminateResult();
        if ("link".equals(t)) return f.createBPLinkResult();
        if ("multiple".equals(t)) return f.createBPMultipleResult();
        return null;
    }

    // ---------------------------------------------------------
    // 2. ArchiMate 3.x & Value Stream Mapping (ArchiMateDiagram)
    // ---------------------------------------------------------
    public static boolean renderArchiMateDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle,
            List<String> warnings
    ) {
        List<Map<String, Object>> elements = SimpleJson.listOfMaps(spec, "elements");
        List<Map<String, Object>> relations = SimpleJson.listOfMaps(spec, "relations");
        boolean hasNesting = false;

        for (Map<String, Object> el : elements) {
            String id = SimpleJson.str(el, "id", SimpleJson.str(el, "name", ""));
            String name = SimpleJson.str(el, "name", "Element");
            String elType = SimpleJson.str(el, "element_type", SimpleJson.str(el, "type", "BusinessProcess"));
            String parentId = SimpleJson.str(el, "parent_id", "");

            String vpType = elType.startsWith("ArchiMate") ? elType : ("ArchiMate" + elType);
            IModelElement model = UniversalModelEngine.createModelElement(vpType, warnings);
            if (model == null) continue;
            model.setName(name);
            UniversalModelEngine.applyMetadataAndProperties(model, el, warnings);

            if (!parentId.isEmpty() && modelById.containsKey(parentId)) {
                try { modelById.get(parentId).addChild(model); } catch (Throwable ignored) {}
            }

            IShapeUIModel shape = createShape(dm, diagram, model,
                    SimpleJson.num(el, "x", 80), SimpleJson.num(el, "y", 80),
                    SimpleJson.num(el, "w", 170), SimpleJson.num(el, "h", 64));

            if (!parentId.isEmpty() && shapeById.containsKey(parentId) && shape != null) {
                try { shapeById.get(parentId).addChild(shape); } catch (Throwable ignored) {}
                parentById.put(id, parentId);
                hasNesting = true;
            }
            register(id, name, model, shape, modelById, shapeById);

            // Apply canonical ArchiMate 3.x layer color if caller didn't override fill
            Map<String, Object> st = SimpleJson.map(el, "style");
            if (shape != null && (st == null || (!st.containsKey("fill") && !st.containsKey("fill_gradient")))) {
                String layerHex = resolveArchiMateLayerColor(elType, SimpleJson.str(el, "layer", ""));
                if (layerHex != null) {
                    Map<String, Object> defStyle = new LinkedHashMap<String, Object>();
                    defStyle.put("fill", layerHex);
                    StyleEngine.applyElementStyle(shape, defStyle, warnings);
                }
            }
            applyOptionalStyle(shape, el, warnings);
        }

        for (Map<String, Object> rel : relations) {
            String src = SimpleJson.str(rel, "source_id", SimpleJson.str(rel, "from", ""));
            String tgt = SimpleJson.str(rel, "target_id", SimpleJson.str(rel, "to", ""));
            String rType = SimpleJson.str(rel, "type", "Association");
            String label = SimpleJson.str(rel, "label", SimpleJson.str(rel, "name", ""));

            IShapeUIModel fromShape = shapeById.get(src);
            IShapeUIModel toShape = shapeById.get(tgt);
            if (fromShape == null || toShape == null) continue;

            String vpRelType = resolveArchiMateRelType(rType);
            IModelElement relModel = UniversalModelEngine.createModelElement(vpRelType, warnings);
            if (relModel == null) continue;
            if (!label.isEmpty()) {
                try { relModel.setName(label); } catch (Throwable ignored) {}
            }
            if (relModel instanceof IRelationship) {
                IModelElement fm = fromShape.getMetaModelElement();
                IModelElement tm = toShape.getMetaModelElement();
                if (fm != null) ((IRelationship) relModel).setFrom(fm);
                if (tm != null) ((IRelationship) relModel).setTo(tm);
            }
            if (relModel instanceof IArchiMateAccess) {
                String acc = SimpleJson.str(rel, "access_type", "").toLowerCase(Locale.ROOT);
                if ("read".equals(acc)) ((IArchiMateAccess) relModel).setAccessType(IArchiMateAccess.ACCESS_TYPE_READ);
                else if ("write".equals(acc)) ((IArchiMateAccess) relModel).setAccessType(IArchiMateAccess.ACCESS_TYPE_WRITE);
                else if ("read_write".equals(acc) || "rw".equals(acc)) ((IArchiMateAccess) relModel).setAccessType(IArchiMateAccess.ACCESS_TYPE_READ_WRITE);
            } else if (relModel instanceof IArchiMateInfluence) {
                String str = SimpleJson.str(rel, "strength", "");
                if (!str.isEmpty()) ((IArchiMateInfluence) relModel).setStrength(str);
            } else if (relModel instanceof IArchiMateAssociation) {
                String dir = SimpleJson.str(rel, "direction", "").toLowerCase(Locale.ROOT);
                if ("to".equals(dir)) ((IArchiMateAssociation) relModel).setDirection(IArchiMateAssociation.DIRECTION_TO);
                else if ("from".equals(dir)) ((IArchiMateAssociation) relModel).setDirection(IArchiMateAssociation.DIRECTION_FROM);
                else if ("both".equals(dir)) ((IArchiMateAssociation) relModel).setDirection(IArchiMateAssociation.DIRECTION_BOTH);
            }
            UniversalModelEngine.applyMetadataAndProperties(relModel, rel, warnings);

            IDiagramElement cEl = dm.createConnector(diagram, relModel, fromShape, toShape, null);
            styleConnector(cEl, connStyle, !label.isEmpty(), rel, warnings);
        }

        return hasNesting;
    }

    private static String resolveArchiMateRelType(String raw) {
        String k = UniversalModelEngine.normalizeKey(raw);
        if ("serving".equals(k) || "usedby".equals(k)) return "ArchiMateUsedBy";
        if ("composition".equals(k)) return "ArchiMateComposition";
        if ("aggregation".equals(k)) return "ArchiMateAggregation";
        if ("assignment".equals(k)) return "ArchiMateAssignment";
        if ("realization".equals(k)) return "ArchiMateRealization";
        if ("access".equals(k)) return "ArchiMateAccess";
        if ("influence".equals(k)) return "ArchiMateInfluence";
        if ("triggering".equals(k) || "trigger".equals(k)) return "ArchiMateTriggering";
        if ("flow".equals(k)) return "ArchiMateFlow";
        if ("specialization".equals(k)) return "ArchiMateSpecialization";
        if ("derived".equals(k)) return "ArchiMateDerived";
        if (raw.startsWith("ArchiMate")) return raw;
        return "ArchiMateAssociation";
    }

    private static String resolveArchiMateLayerColor(String elType, String explicitLayer) {
        String l = explicitLayer.toLowerCase(Locale.ROOT);
        String t = elType.toLowerCase(Locale.ROOT);
        if ("motivation".equals(l) || t.contains("stakeholder") || t.contains("driver") || t.contains("assessment")
                || t.contains("goal") || t.contains("outcome") || t.contains("principle")
                || t.contains("requirement") || t.contains("constraint") || t.contains("meaning") || t.contains("value")) {
            if (!t.contains("valuestream")) return "#E9D8FD";
        }
        if ("strategy".equals(l) || t.contains("resource") || t.contains("capability")
                || t.contains("valuestream") || t.contains("courseofaction")) {
            return "#FDE68A";
        }
        if ("business".equals(l) || t.startsWith("business") || t.contains("contract") || t.contains("product") || t.contains("representation")) {
            return "#FEF9C3";
        }
        if ("application".equals(l) || t.startsWith("application") || t.contains("dataobject")) {
            return "#CCFBF1";
        }
        if ("technology".equals(l) || "physical".equals(l) || t.startsWith("technology") || t.startsWith("infrastructure")
                || t.contains("node") || t.contains("device") || t.contains("systemsoftware")
                || t.contains("network") || t.contains("artifact") || t.contains("equipment")
                || t.contains("facility") || t.contains("material")) {
            return "#DCFCE7";
        }
        if ("implementation".equals(l) || t.contains("workpackage") || t.contains("deliverable")
                || t.contains("plateau") || t.contains("gap") || t.contains("implementation")) {
            return "#FCE7F3";
        }
        if (t.contains("grouping") || t.contains("location")) {
            return "#F1F5F9";
        }
        return "#FEF9C3";
    }

    // ---------------------------------------------------------
    // 3. EPC (EPCDiagram)
    // ---------------------------------------------------------
    public static boolean renderEpcDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory f = IModelElementFactory.instance();
        List<Map<String, Object>> nodes = SimpleJson.listOfMaps(spec, "nodes");
        List<Map<String, Object>> flows = SimpleJson.listOfMaps(spec, "flows");
        if (flows.isEmpty()) flows = SimpleJson.listOfMaps(spec, "relations");

        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String name = SimpleJson.str(n, "name", "Event");
            String kind = SimpleJson.str(n, "kind", SimpleJson.str(n, "type", "event")).toLowerCase(Locale.ROOT);

            String vpType = resolveEpcNodeType(kind);
            IModelElement model = UniversalModelEngine.createModelElement(vpType, warnings);
            if (model == null) continue;
            model.setName(name);
            UniversalModelEngine.applyMetadataAndProperties(model, n, warnings);

            boolean isOp = "and".equals(kind) || "or".equals(kind) || "xor".equals(kind);
            IShapeUIModel shape = createShape(dm, diagram, model,
                    SimpleJson.num(n, "x", 220), SimpleJson.num(n, "y", 80),
                    SimpleJson.num(n, "w", isOp ? 38 : 170), SimpleJson.num(n, "h", isOp ? 38 : 60));
            register(id, name, model, shape, modelById, shapeById);
            applyOptionalStyle(shape, n, warnings);
        }

        for (Map<String, Object> fl : flows) {
            String src = SimpleJson.str(fl, "source_id", SimpleJson.str(fl, "from", ""));
            String tgt = SimpleJson.str(fl, "target_id", SimpleJson.str(fl, "to", ""));
            String fType = SimpleJson.str(fl, "type", "control").toLowerCase(Locale.ROOT);
            String label = SimpleJson.str(fl, "label", SimpleJson.str(fl, "name", ""));

            IShapeUIModel fromShape = shapeById.get(src);
            IShapeUIModel toShape = shapeById.get(tgt);
            if (fromShape == null || toShape == null) continue;

            IRelationship rel;
            if ("info".equals(fType) || "information".equals(fType) || "information_flow".equals(fType)) {
                IEPCInformationFlow info = f.createEPCInformationFlow();
                if (!label.isEmpty()) info.setName(label);
                rel = info;
            } else if ("org".equals(fType) || "assignment".equals(fType) || "org_assignment".equals(fType)) {
                IEPCOrganizationUnitAssignment oa = f.createEPCOrganizationUnitAssignment();
                if (!label.isEmpty()) oa.setName(label);
                rel = oa;
            } else {
                IEPCControlFlow cf = f.createEPCControlFlow();
                if (!label.isEmpty()) cf.setName(label);
                rel = cf;
            }
            if (fromShape.getMetaModelElement() != null) rel.setFrom(fromShape.getMetaModelElement());
            if (toShape.getMetaModelElement() != null) rel.setTo(toShape.getMetaModelElement());
            UniversalModelEngine.applyMetadataAndProperties(rel, fl, warnings);

            IDiagramElement cEl = dm.createConnector(diagram, rel, fromShape, toShape, null);
            styleConnector(cEl, connStyle, !label.isEmpty(), fl, warnings);
        }
        return true;
    }

    private static String resolveEpcNodeType(String kind) {
        if ("function".equals(kind)) return "EPCFunction";
        if ("and".equals(kind)) return "EPCAndOperator";
        if ("or".equals(kind)) return "EPCOrOperator";
        if ("xor".equals(kind)) return "EPCXOROperator";
        if ("org_unit".equals(kind) || "orgunit".equals(kind) || "organization".equals(kind)) return "EPCOrganizationUnit";
        if ("role".equals(kind)) return "EPCRole";
        if ("system".equals(kind) || "it_system".equals(kind)) return "EPCSystem";
        if ("info".equals(kind) || "info_resource".equals(kind) || "document".equals(kind)) return "EPCInformationResource";
        if ("process_path".equals(kind)) return "EPCProcessPath";
        return "EPCEvent";
    }

    // ---------------------------------------------------------
    // 4. Process Map (ProcessMapDiagram)
    // ---------------------------------------------------------
    public static boolean renderProcessMapDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory f = IModelElementFactory.instance();
        if (spec.containsKey("show_as_oval")) {
            UniversalModelEngine.invokeFlexibleSetter(diagram, "setShowProcessAsOval",
                    Boolean.valueOf(SimpleJson.bool(spec, "show_as_oval", false)));
        }

        List<Map<String, Object>> procs = SimpleJson.listOfMaps(spec, "processes");
        List<Map<String, Object>> links = SimpleJson.listOfMaps(spec, "links");
        if (links.isEmpty()) links = SimpleJson.listOfMaps(spec, "relations");
        boolean hasNesting = false;

        for (Map<String, Object> p : procs) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            String name = SimpleJson.str(p, "name", "Process");
            String parentId = SimpleJson.str(p, "parent_id", "");

            IPMProcess pm = f.createPMProcess();
            pm.setName(name);
            UniversalModelEngine.applyMetadataAndProperties(pm, p, warnings);

            if (!parentId.isEmpty() && modelById.containsKey(parentId)) {
                try { modelById.get(parentId).addChild(pm); } catch (Throwable ignored) {}
            }

            IShapeUIModel shape = createShape(dm, diagram, pm,
                    SimpleJson.num(p, "x", 80), SimpleJson.num(p, "y", 80),
                    SimpleJson.num(p, "w", 190), SimpleJson.num(p, "h", 74));
            if (!parentId.isEmpty() && shapeById.containsKey(parentId) && shape != null) {
                try { shapeById.get(parentId).addChild(shape); } catch (Throwable ignored) {}
                parentById.put(id, parentId);
                hasNesting = true;
            }
            register(id, name, pm, shape, modelById, shapeById);
            applyOptionalStyle(shape, p, warnings);
        }

        for (Map<String, Object> lk : links) {
            String src = SimpleJson.str(lk, "source_id", SimpleJson.str(lk, "from", ""));
            String tgt = SimpleJson.str(lk, "target_id", SimpleJson.str(lk, "to", ""));
            String label = SimpleJson.str(lk, "label", SimpleJson.str(lk, "name", ""));

            IShapeUIModel fromShape = shapeById.get(src);
            IShapeUIModel toShape = shapeById.get(tgt);
            if (fromShape == null || toShape == null) continue;

            IPMProcessLink pl = f.createPMProcessLink();
            if (!label.isEmpty()) pl.setName(label);
            if (fromShape.getMetaModelElement() != null) pl.setFrom(fromShape.getMetaModelElement());
            if (toShape.getMetaModelElement() != null) pl.setTo(toShape.getMetaModelElement());
            UniversalModelEngine.applyMetadataAndProperties(pl, lk, warnings);

            IDiagramElement cEl = dm.createConnector(diagram, pl, fromShape, toShape, null);
            styleConnector(cEl, connStyle, !label.isEmpty(), lk, warnings);
        }
        return hasNesting || !procs.isEmpty();
    }

    // ---------------------------------------------------------
    // 5. Organization Chart (OrganizationChart)
    // ---------------------------------------------------------
    public static boolean renderOrgChartDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory f = IModelElementFactory.instance();
        List<Map<String, Object>> units = SimpleJson.listOfMaps(spec, "units");
        List<Map<String, Object>> links = SimpleJson.listOfMaps(spec, "links");

        for (Map<String, Object> u : units) {
            String id = SimpleJson.str(u, "id", SimpleJson.str(u, "name", ""));
            String name = SimpleJson.str(u, "name", "Unit");
            String role = SimpleJson.str(u, "role", "");
            String display = role.isEmpty() ? name : (name + "\n(" + role + ")");

            IOCUnit unit = f.createOCUnit();
            unit.setName(display);
            UniversalModelEngine.applyMetadataAndProperties(unit, u, warnings);

            IShapeUIModel shape = createShape(dm, diagram, unit,
                    SimpleJson.num(u, "x", 240), SimpleJson.num(u, "y", 60),
                    SimpleJson.num(u, "w", 170), SimpleJson.num(u, "h", 64));
            register(id, name, unit, shape, modelById, shapeById);
            applyOptionalStyle(shape, u, warnings);
        }

        // Auto-wire parent_id -> child links when explicit links are absent
        if (links.isEmpty()) {
            for (Map<String, Object> u : units) {
                String id = SimpleJson.str(u, "id", SimpleJson.str(u, "name", ""));
                String parentId = SimpleJson.str(u, "parent_id", "");
                if (!parentId.isEmpty() && shapeById.containsKey(parentId) && shapeById.containsKey(id)) {
                    IShapeUIModel fromShape = shapeById.get(parentId);
                    IShapeUIModel toShape = shapeById.get(id);
                    IOCLine line = f.createOCLine();
                    if (fromShape.getMetaModelElement() != null) line.setFrom(fromShape.getMetaModelElement());
                    if (toShape.getMetaModelElement() != null) line.setTo(toShape.getMetaModelElement());
                    IDiagramElement cEl = dm.createConnector(diagram, line, fromShape, toShape, null);
                    styleConnector(cEl, connStyle, false, null, warnings);
                }
            }
        } else {
            for (Map<String, Object> lk : links) {
                String src = SimpleJson.str(lk, "source_id", SimpleJson.str(lk, "from", ""));
                String tgt = SimpleJson.str(lk, "target_id", SimpleJson.str(lk, "to", ""));
                String label = SimpleJson.str(lk, "label", "");
                IShapeUIModel fromShape = shapeById.get(src);
                IShapeUIModel toShape = shapeById.get(tgt);
                if (fromShape == null || toShape == null) continue;

                IOCLine line = f.createOCLine();
                if (!label.isEmpty()) line.setName(label);
                if (fromShape.getMetaModelElement() != null) line.setFrom(fromShape.getMetaModelElement());
                if (toShape.getMetaModelElement() != null) line.setTo(toShape.getMetaModelElement());
                IDiagramElement cEl = dm.createConnector(diagram, line, fromShape, toShape, null);
                styleConnector(cEl, connStyle, !label.isEmpty(), lk, warnings);
            }
        }
        return true;
    }

    // ---------------------------------------------------------
    // 6. Decision Model (DecisionModelDiagram)
    // ---------------------------------------------------------
    public static boolean renderDecisionModelDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory f = IModelElementFactory.instance();
        List<Map<String, Object>> decisions = SimpleJson.listOfMaps(spec, "decisions");
        List<Map<String, Object>> families = SimpleJson.listOfMaps(spec, "rule_families");
        List<Map<String, Object>> relations = SimpleJson.listOfMaps(spec, "relations");

        for (Map<String, Object> d : decisions) {
            String id = SimpleJson.str(d, "id", SimpleJson.str(d, "name", ""));
            String name = SimpleJson.str(d, "name", "Business Decision");
            IDMBusinessDecision dec = f.createDMBusinessDecision();
            dec.setName(name);
            UniversalModelEngine.applyMetadataAndProperties(dec, d, warnings);

            IShapeUIModel shape = createShape(dm, diagram, dec,
                    SimpleJson.num(d, "x", 260), SimpleJson.num(d, "y", 60),
                    SimpleJson.num(d, "w", 210), SimpleJson.num(d, "h", 72));
            register(id, name, dec, shape, modelById, shapeById);
            applyOptionalStyle(shape, d, warnings);
        }

        for (Map<String, Object> rfSpec : families) {
            String id = SimpleJson.str(rfSpec, "id", SimpleJson.str(rfSpec, "name", ""));
            String name = SimpleJson.str(rfSpec, "name", "Rule Family");
            IDMRuleFamily rf = f.createDMRuleFamily();
            rf.setName(name);
            for (String condText : strList(rfSpec, "conditions")) {
                IDMCondition c = rf.createDMCondition();
                c.setName(condText);
            }
            for (String concText : strList(rfSpec, "conclusions")) {
                IDMConclusionValue cv = rf.createDMConclusionValue();
                cv.setName(concText);
            }
            UniversalModelEngine.applyMetadataAndProperties(rf, rfSpec, warnings);

            IShapeUIModel shape = createShape(dm, diagram, rf,
                    SimpleJson.num(rfSpec, "x", 180), SimpleJson.num(rfSpec, "y", 220),
                    SimpleJson.num(rfSpec, "w", 220), SimpleJson.num(rfSpec, "h", 96));
            register(id, name, rf, shape, modelById, shapeById);
            applyOptionalStyle(shape, rfSpec, warnings);
        }

        for (Map<String, Object> rel : relations) {
            String src = SimpleJson.str(rel, "source_id", SimpleJson.str(rel, "from", ""));
            String tgt = SimpleJson.str(rel, "target_id", SimpleJson.str(rel, "to", ""));
            String rType = SimpleJson.str(rel, "type", "influence").toLowerCase(Locale.ROOT);
            String label = SimpleJson.str(rel, "label", "");

            IShapeUIModel fromShape = shapeById.get(src);
            IShapeUIModel toShape = shapeById.get(tgt);
            if (fromShape == null || toShape == null) continue;

            IRelationship relM;
            if ("decision_rule".equals(rType) || "rule_family".equals(rType) || "realizes".equals(rType)) {
                IDMDecisionRuleFamilyRelationship dr = f.createDMDecisionRuleFamilyRelationship();
                if (!label.isEmpty()) dr.setName(label);
                relM = dr;
            } else {
                IDMInfluence inf = f.createDMInfluence();
                if (!label.isEmpty()) inf.setName(label);
                relM = inf;
            }
            if (fromShape.getMetaModelElement() != null) relM.setFrom(fromShape.getMetaModelElement());
            if (toShape.getMetaModelElement() != null) relM.setTo(toShape.getMetaModelElement());
            UniversalModelEngine.applyMetadataAndProperties(relM, rel, warnings);

            IDiagramElement cEl = dm.createConnector(diagram, relM, fromShape, toShape, null);
            styleConnector(cEl, connStyle, !label.isEmpty(), rel, warnings);
        }
        return true;
    }

    // ---------------------------------------------------------
    // 7. Decision Table (DTBDecisionTableEditorDiagram)
    // ---------------------------------------------------------
    public static boolean renderDecisionTableDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            List<String> warnings
    ) {
        IModelElementFactory f = IModelElementFactory.instance();
        String tableName = SimpleJson.str(spec, "name", "Decision Table");
        IDTBDecisionTable dt = f.createDTBDecisionTable();
        dt.setName(tableName);
        try { dt.setDiagramId(diagram.getId()); } catch (Throwable ignored) {}
        UniversalModelEngine.applyMetadataAndProperties(dt, spec, warnings);

        List<String> condNames = strList(spec, "conditions");
        List<String> actNames = strList(spec, "actions");
        List<Map<String, Object>> ruleSpecs = SimpleJson.listOfMaps(spec, "rules");

        List<IDTBCondition> conds = new ArrayList<IDTBCondition>();
        for (String cn : condNames) {
            IDTBCondition c = f.createDTBCondition();
            c.setName(cn);
            c.setDescription(cn);
            dt.addCondition(c);
            conds.add(c);
        }

        List<IDTBAction> acts = new ArrayList<IDTBAction>();
        for (String an : actNames) {
            IDTBAction a = f.createDTBAction();
            a.setName(an);
            a.setDescription(an);
            dt.addAction(a);
            acts.add(a);
        }

        int rIdx = 1;
        for (Map<String, Object> rs : ruleSpecs) {
            String rName = SimpleJson.str(rs, "name", "R" + rIdx);
            IDTBRule rule = f.createDTBRule();
            rule.setName(rName);
            rule.setDescription(SimpleJson.str(rs, "description", rName));
            dt.addRule(rule);

            List<String> cVals = strList(rs, "when");
            if (cVals.isEmpty()) cVals = strList(rs, "conditions");
            for (int i = 0; i < conds.size() && i < cVals.size(); i++) {
                IDTBRuleConditionValue cv = f.createDTBRuleConditionValue();
                cv.setRule(rule);
                cv.setCondition(conds.get(i));
                cv.setName(cVals.get(i));
                cv.setDescription(cVals.get(i));
                dt.addRuleConditionValue(cv);
            }

            List<String> aVals = strList(rs, "then");
            if (aVals.isEmpty()) aVals = strList(rs, "actions");
            for (int i = 0; i < acts.size() && i < aVals.size(); i++) {
                IDTBRuleActionValue av = f.createDTBRuleActionValue();
                av.setRule(rule);
                av.setAction(acts.get(i));
                av.setName(aVals.get(i));
                av.setDescription(aVals.get(i));
                dt.addRuleActionValue(av);
            }
            rIdx++;
        }

        // Bind DecisionTable model to the DTBDecisionTableEditorDiagram
        try {
            Method getAddr = dt.getClass().getMethod("getAddress");
            Object addr = getAddr.invoke(dt);
            if (addr != null) {
                UniversalModelEngine.invokeFlexibleSetter(diagram, "setDecisionTableModelAddress", String.valueOf(addr));
            }
        } catch (Throwable ignored) {}

        modelById.put(tableName, dt);
        return true;
    }

    // ---------------------------------------------------------
    // 8. Business Motivation Model & Business Rules (BusinessMotivationModelDiagram)
    // ---------------------------------------------------------
    public static boolean renderBmmDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory f = IModelElementFactory.instance();
        List<Map<String, Object>> elements = SimpleJson.listOfMaps(spec, "elements");
        List<Map<String, Object>> rules = SimpleJson.listOfMaps(spec, "rules");
        List<Map<String, Object>> relations = SimpleJson.listOfMaps(spec, "relations");

        for (Map<String, Object> el : elements) {
            String id = SimpleJson.str(el, "id", SimpleJson.str(el, "name", ""));
            String name = SimpleJson.str(el, "name", "Goal");
            String elType = SimpleJson.str(el, "element_type", SimpleJson.str(el, "type", "Goal"));
            String vpType = resolveBmmType(elType);

            IModelElement model = UniversalModelEngine.createModelElement(vpType, warnings);
            if (model == null) continue;
            model.setName(name);
            if (model instanceof IBusinessRule) {
                String ruleText = SimpleJson.str(el, "rule_text", SimpleJson.str(el, "description", name));
                ((IBusinessRule) model).setRuleText(ruleText);
            }
            UniversalModelEngine.applyMetadataAndProperties(model, el, warnings);

            IShapeUIModel shape = createShape(dm, diagram, model,
                    SimpleJson.num(el, "x", 80), SimpleJson.num(el, "y", 80),
                    SimpleJson.num(el, "w", 190), SimpleJson.num(el, "h", 68));
            register(id, name, model, shape, modelById, shapeById);
            applyOptionalStyle(shape, el, warnings);
        }

        for (Map<String, Object> r : rules) {
            String id = SimpleJson.str(r, "id", SimpleJson.str(r, "name", ""));
            String name = SimpleJson.str(r, "name", "Business Rule");
            String ruleText = SimpleJson.str(r, "rule_text", SimpleJson.str(r, "text", name));

            IBusinessRule br = f.createBusinessRule();
            br.setName(name);
            br.setRuleText(ruleText);
            UniversalModelEngine.applyMetadataAndProperties(br, r, warnings);

            IShapeUIModel shape = createShape(dm, diagram, br,
                    SimpleJson.num(r, "x", 80), SimpleJson.num(r, "y", 260),
                    SimpleJson.num(r, "w", 230), SimpleJson.num(r, "h", 72));
            register(id, name, br, shape, modelById, shapeById);
            applyOptionalStyle(shape, r, warnings);
        }

        for (Map<String, Object> rel : relations) {
            String src = SimpleJson.str(rel, "source_id", SimpleJson.str(rel, "from", ""));
            String tgt = SimpleJson.str(rel, "target_id", SimpleJson.str(rel, "to", ""));
            String rType = SimpleJson.str(rel, "type", "relationship").toLowerCase(Locale.ROOT);
            String label = SimpleJson.str(rel, "label", SimpleJson.str(rel, "name", ""));

            IShapeUIModel fromShape = shapeById.get(src);
            IShapeUIModel toShape = shapeById.get(tgt);
            if (fromShape == null || toShape == null) continue;

            IRelationship relM = "composition".equals(rType)
                    ? f.createBMMComposition()
                    : f.createBMMRelationship();
            if (!label.isEmpty()) relM.setName(label);
            if (fromShape.getMetaModelElement() != null) relM.setFrom(fromShape.getMetaModelElement());
            if (toShape.getMetaModelElement() != null) relM.setTo(toShape.getMetaModelElement());
            UniversalModelEngine.applyMetadataAndProperties(relM, rel, warnings);

            IDiagramElement cEl = dm.createConnector(diagram, relM, fromShape, toShape, null);
            styleConnector(cEl, connStyle, !label.isEmpty(), rel, warnings);
        }
        return true;
    }

    private static String resolveBmmType(String raw) {
        String k = UniversalModelEngine.normalizeKey(raw);
        if ("businessrule".equals(k) || "rule".equals(k)) return "BusinessRule";
        if ("vision".equals(k)) return "BMMVision";
        if ("mission".equals(k)) return "BMMMission";
        if ("goal".equals(k)) return "BMMGoal";
        if ("objective".equals(k)) return "BMMObjective";
        if ("strategy".equals(k)) return "BMMStrategy";
        if ("tactic".equals(k)) return "BMMTactic";
        if ("businesspolicy".equals(k) || "policy".equals(k)) return "BMMBusinessPolicy";
        if ("internalinfluencer".equals(k)) return "BMMInternalInfluencer";
        if ("externalinfluencer".equals(k)) return "BMMExternalInfluencer";
        if ("assessment".equals(k)) return "BMMAssessment";
        if ("risk".equals(k)) return "BMMRisk";
        if ("potentialreward".equals(k) || "reward".equals(k)) return "BMMPotentialReward";
        if ("organizationunit".equals(k) || "orgunit".equals(k)) return "BMMOrganizationUnit";
        if ("businessprocess".equals(k) || "process".equals(k)) return "BMMBusinessProcess";
        if ("asset".equals(k)) return "BMMAsset";
        if ("liability".equals(k)) return "BMMLiability";
        if (raw.startsWith("BMM")) return raw;
        return "BMM" + raw;
    }

    // ---------------------------------------------------------
    // Shared helpers
    // ---------------------------------------------------------
    @SuppressWarnings("unchecked")
    private static List<String> strList(Map<String, Object> m, String key) {
        List<String> out = new ArrayList<String>();
        if (m == null) return out;
        Object raw = m.get(key);
        if (raw instanceof List) {
            for (Object item : (List<Object>) raw) {
                if (item != null) out.add(String.valueOf(item));
            }
        }
        return out;
    }

    private static IShapeUIModel createShape(
            DiagramManager dm,
            IDiagramUIModel diagram,
            IModelElement model,
            int x,
            int y,
            int w,
            int h
    ) {
        IDiagramElement el = dm.createDiagramElement(diagram, model);
        if (!(el instanceof IShapeUIModel)) return null;
        IShapeUIModel shape = (IShapeUIModel) el;
        shape.setBounds(x, y, Math.max(24, w), Math.max(24, h));
        try {
            shape.setRequestResetCaption(true);
            shape.setRequestResetCaptionSize(true);
        } catch (Throwable ignored) {}
        return shape;
    }

    private static void register(
            String id,
            String name,
            IModelElement model,
            IShapeUIModel shape,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById
    ) {
        if (model != null) {
            if (!id.isEmpty()) modelById.put(id, model);
            if (!name.isEmpty() && !modelById.containsKey(name)) modelById.put(name, model);
        }
        if (shape != null) {
            if (!id.isEmpty()) shapeById.put(id, shape);
            if (!name.isEmpty() && !shapeById.containsKey(name)) shapeById.put(name, shape);
        }
    }

    private static void applyOptionalStyle(IShapeUIModel shape, Map<String, Object> spec, List<String> warnings) {
        if (shape == null || spec == null) return;
        Map<String, Object> st = SimpleJson.map(spec, "style");
        if (st != null && !st.isEmpty()) {
            StyleEngine.applyElementStyle(shape, st, warnings);
        }
    }

    private static void styleConnector(
            IDiagramElement cEl,
            int connStyle,
            boolean showName,
            Map<String, Object> spec,
            List<String> warnings
    ) {
        if (!(cEl instanceof IConnectorUIModel)) return;
        IConnectorUIModel conn = (IConnectorUIModel) cEl;
        try {
            conn.setConnectorStyle(connStyle);
            conn.setConnectorLineJumps(IConnectorUIModel.CLJ_ARC);
            if (showName) {
                conn.setShowConnectorName(IDiagramUIModel.SHOW_CONNECTOR_NAME_YES);
            }
            conn.setRequestResetCaption(true);
            conn.setRequestResetCaptionSize(true);
        } catch (Throwable ignored) {}
        if (spec != null) {
            Map<String, Object> st = SimpleJson.map(spec, "style");
            if (st != null && !st.isEmpty()) {
                StyleEngine.applyElementStyle(conn, st, warnings);
            }
        }
    }
}
