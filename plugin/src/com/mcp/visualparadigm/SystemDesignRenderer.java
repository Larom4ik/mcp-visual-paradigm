package com.mcp.visualparadigm;

import com.vp.plugin.DiagramManager;
import com.vp.plugin.diagram.IConnectorUIModel;
import com.vp.plugin.diagram.IDiagramElement;
import com.vp.plugin.diagram.IDiagramUIModel;
import com.vp.plugin.diagram.IShapeUIModel;
import com.vp.plugin.model.IActivityFinalNode;
import com.vp.plugin.model.IAnchor;
import com.vp.plugin.model.IAttribute;
import com.vp.plugin.model.IClass;
import com.vp.plugin.model.IConstraintElement;
import com.vp.plugin.model.IControlFlow;
import com.vp.plugin.model.IDecisionNode;
import com.vp.plugin.model.IDependency;
import com.vp.plugin.model.IFlowFinalNode;
import com.vp.plugin.model.IForkNode;
import com.vp.plugin.model.IGeneralization;
import com.vp.plugin.model.IInitialNode;
import com.vp.plugin.model.IInstanceSpecification;
import com.vp.plugin.model.IInteractionActor;
import com.vp.plugin.model.IInteractionLifeLine;
import com.vp.plugin.model.IInteractionOccurrence;
import com.vp.plugin.model.IJoinNode;
import com.vp.plugin.model.ILifeLine;
import com.vp.plugin.model.ILink;
import com.vp.plugin.model.IMergeNode;
import com.vp.plugin.model.IModelElement;
import com.vp.plugin.model.IPackage;
import com.vp.plugin.model.IPort;
import com.vp.plugin.model.IProfile;
import com.vp.plugin.model.IRelationship;
import com.vp.plugin.model.ISlot;
import com.vp.plugin.model.IStateCondition;
import com.vp.plugin.model.IStereotype;
import com.vp.plugin.model.ITimeMessage;
import com.vp.plugin.model.ITimeUnit;
import com.vp.plugin.model.ITimingFrame;
import com.vp.plugin.model.factory.IModelElementFactory;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Native OpenAPI renderers for the 7 additional UML 2.5 diagrams
 * (Object, Package, Composite Structure, Communication, Interaction Overview, Timing, Profile),
 * Data Flow Diagram (DFD), and universal UML Constraints.
 */
public final class SystemDesignRenderer {

    private SystemDesignRenderer() {}

    // ---------------------------------------------------------
    // 1. UML Object Diagram
    // ---------------------------------------------------------
    public static boolean renderObjectDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> objects = SimpleJson.listOfMaps(spec, "objects");
        List<Map<String, Object>> links = SimpleJson.listOfMaps(spec, "links");
        if (links.isEmpty()) links = SimpleJson.listOfMaps(spec, "relations");

        for (Map<String, Object> o : objects) {
            String id = SimpleJson.str(o, "id", SimpleJson.str(o, "name", ""));
            String name = SimpleJson.str(o, "name", "obj");
            String classifier = SimpleJson.str(o, "classifier", "");

            IInstanceSpecification inst = factory.createInstanceSpecification();
            inst.setName(classifier.isEmpty() ? name : (name + " : " + classifier));
            UniversalModelEngine.applyMetadataAndProperties(inst, o, warnings);

            for (String slotText : SimpleJson.listOfStrings(o, "slots")) {
                if (slotText == null || slotText.trim().isEmpty()) continue;
                try {
                    ISlot slot = factory.createSlot();
                    slot.setName(slotText.trim());
                    inst.addSlot(slot);
                } catch (Throwable ignored) {}
            }

            modelById.put(id, inst);
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, inst);
            applyBoundsAndCaption(shape, o, 80, 80, 180, 80);
            shapeById.put(id, shape);
        }

        for (Map<String, Object> r : links) {
            String srcId = SimpleJson.str(r, "source_id", "");
            String tgtId = SimpleJson.str(r, "target_id", "");
            String label = SimpleJson.str(r, "name", "");
            IModelElement srcM = modelById.get(srcId);
            IModelElement tgtM = modelById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            ILink link = factory.createLink();
            link.setFrom(srcM);
            link.setTo(tgtM);
            if (!label.isEmpty()) link.setName(label);
            IDiagramElement conn = dm.createConnector(diagram, link, srcS, tgtS, null);
            styleConn(conn, connStyle, label);
        }
        return false;
    }

    // ---------------------------------------------------------
    // 2. UML Package Diagram
    // ---------------------------------------------------------
    public static boolean renderPackageDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> pkgs = SimpleJson.listOfMaps(spec, "packages");
        List<Map<String, Object>> rels = SimpleJson.listOfMaps(spec, "relations");
        boolean hasNesting = false;

        for (Map<String, Object> p : pkgs) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            String name = SimpleJson.str(p, "name", "Package");
            String kind = SimpleJson.str(p, "kind", "Package");

            IModelElement model;
            if ("Model".equalsIgnoreCase(kind)) {
                model = UniversalModelEngine.createModelElement("Model", warnings);
                if (model == null) model = factory.createPackage();
            } else {
                IPackage pkg = factory.createPackage();
                if ("Subsystem".equalsIgnoreCase(kind)) {
                    UniversalModelEngine.addStereotypeSafe(pkg, "subsystem");
                }
                model = pkg;
            }
            model.setName(name);
            UniversalModelEngine.applyMetadataAndProperties(model, p, warnings);
            modelById.put(id, model);
        }

        for (Map<String, Object> p : pkgs) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            String pid = SimpleJson.str(p, "parent_id", "");
            if (!pid.isEmpty() && !pid.equals(id) && modelById.containsKey(pid) && modelById.containsKey(id)) {
                try { modelById.get(pid).addChild(modelById.get(id)); } catch (Throwable ignored) {}
                parentById.put(id, pid);
                hasNesting = true;
            }
        }

        for (Map<String, Object> p : pkgs) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, modelById.get(id));
            applyBoundsAndCaption(shape, p, 60, 60, 220, 110);
            shapeById.put(id, shape);
        }

        for (Map<String, Object> p : pkgs) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            String pid = SimpleJson.str(p, "parent_id", "");
            if (!pid.isEmpty() && shapeById.containsKey(pid) && shapeById.containsKey(id)) {
                try { shapeById.get(pid).addChild(shapeById.get(id)); } catch (Throwable ignored) {}
            }
        }

        for (Map<String, Object> r : rels) {
            String srcId = SimpleJson.str(r, "source_id", "");
            String tgtId = SimpleJson.str(r, "target_id", "");
            String rType = SimpleJson.str(r, "type", "Dependency");
            String label = SimpleJson.str(r, "name", "");
            IModelElement srcM = modelById.get(srcId);
            IModelElement tgtM = modelById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            if ("Containment".equalsIgnoreCase(rType)) {
                IModelElement cont = UniversalModelEngine.createModelElement("Containment", warnings);
                if (cont instanceof IRelationship) {
                    ((IRelationship) cont).setFrom(srcM);
                    ((IRelationship) cont).setTo(tgtM);
                    IDiagramElement conn = dm.createConnector(diagram, cont, srcS, tgtS, null);
                    styleConn(conn, connStyle, "");
                    continue;
                }
            }
            IDependency dep = factory.createDependency();
            dep.setFrom(srcM);
            dep.setTo(tgtM);
            if ("PackageImport".equalsIgnoreCase(rType)) {
                UniversalModelEngine.addStereotypeSafe(dep, "import");
            } else if ("PackageMerge".equalsIgnoreCase(rType)) {
                UniversalModelEngine.addStereotypeSafe(dep, "merge");
            } else if ("ElementImport".equalsIgnoreCase(rType) || "Access".equalsIgnoreCase(rType)) {
                UniversalModelEngine.addStereotypeSafe(dep, "access");
            }
            if (!label.isEmpty()) dep.setName(label);
            IDiagramElement conn = dm.createConnector(diagram, dep, srcS, tgtS, null);
            styleConn(conn, connStyle, label);
        }
        return hasNesting;
    }

    // ---------------------------------------------------------
    // 3. UML Composite Structure Diagram
    // ---------------------------------------------------------
    public static boolean renderCompositeStructureDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> nodes = SimpleJson.listOfMaps(spec, "nodes");
        List<Map<String, Object>> rels = SimpleJson.listOfMaps(spec, "connectors");
        if (rels.isEmpty()) rels = SimpleJson.listOfMaps(spec, "relations");
        boolean hasNesting = false;

        // Pass 1: create container roots first (StructuredClass, Collaboration)
        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String name = SimpleJson.str(n, "name", "Part");
            String kind = SimpleJson.str(n, "kind", "Part");
            String classifier = SimpleJson.str(n, "classifier", "");
            String mult = SimpleJson.str(n, "multiplicity", "");
            String displayName = classifier.isEmpty() ? name : (name + " : " + classifier);
            if (!mult.isEmpty()) displayName = displayName + " [" + mult + "]";

            IModelElement model;
            if ("Collaboration".equalsIgnoreCase(kind)) {
                model = UniversalModelEngine.createModelElement("Collaboration2", warnings);
                if (model == null) model = factory.createClass();
                model.setName(name);
            } else if ("CollaborationUse".equalsIgnoreCase(kind)) {
                model = UniversalModelEngine.createModelElement("CollaborationOccurrence", warnings);
                if (model == null) model = factory.createClass();
                model.setName(displayName);
            } else if ("Port".equalsIgnoreCase(kind)) {
                IPort port = factory.createPort();
                port.setName(name);
                model = port;
            } else if ("StructuredClass".equalsIgnoreCase(kind)) {
                IClass cls = factory.createClass();
                cls.setName(name);
                model = cls;
            } else {
                // Part (internal role inside StructuredClass)
                model = UniversalModelEngine.createModelElement("Part", warnings);
                if (model == null) {
                    IClass partCls = factory.createClass();
                    partCls.setName(displayName);
                    model = partCls;
                } else {
                    model.setName(displayName);
                }
            }
            UniversalModelEngine.applyMetadataAndProperties(model, n, warnings);
            modelById.put(id, model);
        }

        // Pass 2: parent-child model hierarchy
        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String pid = SimpleJson.str(n, "parent_id", "");
            if (!pid.isEmpty() && !pid.equals(id) && modelById.containsKey(pid) && modelById.containsKey(id)) {
                try { modelById.get(pid).addChild(modelById.get(id)); } catch (Throwable ignored) {}
                parentById.put(id, pid);
                hasNesting = true;
            }
        }

        // Pass 3: shapes (roots before children)
        for (Map<String, Object> n : nodes) {
            if (!SimpleJson.str(n, "parent_id", "").isEmpty()) continue;
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, modelById.get(id));
            applyBoundsAndCaption(shape, n, 70, 70, 320, 200);
            shapeById.put(id, shape);
        }
        for (Map<String, Object> n : nodes) {
            String pid = SimpleJson.str(n, "parent_id", "");
            if (pid.isEmpty()) continue;
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String kind = SimpleJson.str(n, "kind", "Part");
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, modelById.get(id));
            applyBoundsAndCaption(shape, n, 110, 120, "Port".equalsIgnoreCase(kind) ? 20 : 170, "Port".equalsIgnoreCase(kind) ? 20 : 68);
            if (shapeById.containsKey(pid)) {
                try { shapeById.get(pid).addChild(shape); } catch (Throwable ignored) {}
            }
            shapeById.put(id, shape);
        }

        // Pass 4: connectors
        for (Map<String, Object> r : rels) {
            String srcId = SimpleJson.str(r, "source_id", "");
            String tgtId = SimpleJson.str(r, "target_id", "");
            String label = SimpleJson.str(r, "name", "");
            IModelElement srcM = modelById.get(srcId);
            IModelElement tgtM = modelById.get(tgtId);
            IShapeUIModel srcS = shapeById.get(srcId);
            IShapeUIModel tgtS = shapeById.get(tgtId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            IModelElement cModel = UniversalModelEngine.createModelElement("Connector", warnings);
            if (cModel instanceof IRelationship) {
                ((IRelationship) cModel).setFrom(srcM);
                ((IRelationship) cModel).setTo(tgtM);
                if (!label.isEmpty()) cModel.setName(label);
                IDiagramElement conn = dm.createConnector(diagram, cModel, srcS, tgtS, null);
                styleConn(conn, connStyle, label);
            } else {
                ILink link = factory.createLink();
                link.setFrom(srcM);
                link.setTo(tgtM);
                if (!label.isEmpty()) link.setName(label);
                IDiagramElement conn = dm.createConnector(diagram, link, srcS, tgtS, null);
                styleConn(conn, connStyle, label);
            }
        }
        return hasNesting;
    }

    // ---------------------------------------------------------
    // 4. UML Communication Diagram
    // ---------------------------------------------------------
    public static boolean renderCommunicationDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> parts = SimpleJson.listOfMaps(spec, "participants");
        List<Map<String, Object>> msgs = SimpleJson.listOfMaps(spec, "messages");

        for (Map<String, Object> p : parts) {
            String id = SimpleJson.str(p, "id", SimpleJson.str(p, "name", ""));
            String name = SimpleJson.str(p, "name", "Lifeline");
            String kind = SimpleJson.str(p, "kind", "Lifeline");
            IModelElement model;
            if ("Actor".equalsIgnoreCase(kind)) {
                IInteractionActor act = factory.createInteractionActor();
                act.setName(name);
                model = act;
            } else {
                IInteractionLifeLine lf = factory.createInteractionLifeLine();
                lf.setName(name);
                model = lf;
            }
            UniversalModelEngine.applyMetadataAndProperties(model, p, warnings);
            modelById.put(id, model);
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, model);
            applyBoundsAndCaption(shape, p, 80, 90, "Actor".equalsIgnoreCase(kind) ? 70 : 160, "Actor".equalsIgnoreCase(kind) ? 85 : 64);
            shapeById.put(id, shape);
        }

        // Group numbered messages per pair so parallel calls appear cleanly on links
        Map<String, StringBuilder> pairLabels = new LinkedHashMap<String, StringBuilder>();
        Map<String, String[]> pairEnds = new LinkedHashMap<String, String[]>();
        for (Map<String, Object> m : msgs) {
            String sId = SimpleJson.str(m, "source_id", "");
            String tId = SimpleJson.str(m, "target_id", "");
            String seq = SimpleJson.str(m, "seq_no", "1");
            String lbl = SimpleJson.str(m, "label", "");
            if (sId.isEmpty() || tId.isEmpty()) continue;
            String key = sId + "->" + tId;
            String entry = seq + ": " + lbl;
            if (!pairLabels.containsKey(key)) {
                pairLabels.put(key, new StringBuilder(entry));
                pairEnds.put(key, new String[] { sId, tId });
            } else {
                pairLabels.get(key).append(" | ").append(entry);
            }
        }

        for (Map.Entry<String, StringBuilder> e : pairLabels.entrySet()) {
            String[] ends = pairEnds.get(e.getKey());
            IModelElement srcM = modelById.get(ends[0]);
            IModelElement tgtM = modelById.get(ends[1]);
            IShapeUIModel srcS = shapeById.get(ends[0]);
            IShapeUIModel tgtS = shapeById.get(ends[1]);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            IModelElement linkModel = UniversalModelEngine.createModelElement("InteractionLifeLineLink", warnings);
            if (!(linkModel instanceof IRelationship)) {
                linkModel = factory.createLink();
            }
            ((IRelationship) linkModel).setFrom(srcM);
            ((IRelationship) linkModel).setTo(tgtM);
            String fullLabel = e.getValue().toString();
            linkModel.setName(fullLabel);
            IDiagramElement conn = dm.createConnector(diagram, linkModel, srcS, tgtS, null);
            styleConn(conn, IConnectorUIModel.CS_OBLIQUE, fullLabel);
        }
        return false;
    }

    // ---------------------------------------------------------
    // 5. UML Interaction Overview Diagram
    // ---------------------------------------------------------
    public static boolean renderInteractionOverviewDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> nodes = SimpleJson.listOfMaps(spec, "nodes");
        List<Map<String, Object>> flows = SimpleJson.listOfMaps(spec, "flows");

        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String name = SimpleJson.str(n, "name", "ref");
            String kind = SimpleJson.str(n, "kind", "InteractionUse");

            IModelElement model;
            if ("Initial".equalsIgnoreCase(kind)) {
                IInitialNode init = factory.createInitialNode();
                init.setName(name);
                model = init;
            } else if ("Final".equalsIgnoreCase(kind)) {
                IActivityFinalNode fin = factory.createActivityFinalNode();
                fin.setName(name);
                model = fin;
            } else if ("FlowFinal".equalsIgnoreCase(kind)) {
                IFlowFinalNode ff = factory.createFlowFinalNode();
                ff.setName(name);
                model = ff;
            } else if ("Decision".equalsIgnoreCase(kind)) {
                IDecisionNode dec = factory.createDecisionNode();
                dec.setName(name);
                model = dec;
            } else if ("Merge".equalsIgnoreCase(kind)) {
                IMergeNode mrg = factory.createMergeNode();
                mrg.setName(name);
                model = mrg;
            } else if ("Fork".equalsIgnoreCase(kind)) {
                IForkNode fk = factory.createForkNode();
                fk.setName(name);
                model = fk;
            } else if ("Join".equalsIgnoreCase(kind)) {
                IJoinNode jn = factory.createJoinNode();
                jn.setName(name);
                model = jn;
            } else {
                IInteractionOccurrence occ = factory.createInteractionOccurrence();
                occ.setName(name);
                model = occ;
            }
            UniversalModelEngine.applyMetadataAndProperties(model, n, warnings);
            modelById.put(id, model);
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, model);
            applyBoundsAndCaption(shape, n, 240, 80, 190, 76);
            shapeById.put(id, shape);
        }

        for (Map<String, Object> f : flows) {
            String sId = SimpleJson.str(f, "source_id", "");
            String tId = SimpleJson.str(f, "target_id", "");
            String guard = SimpleJson.str(f, "guard", SimpleJson.str(f, "name", ""));
            IModelElement srcM = modelById.get(sId);
            IModelElement tgtM = modelById.get(tId);
            IShapeUIModel srcS = shapeById.get(sId);
            IShapeUIModel tgtS = shapeById.get(tId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            IControlFlow cf = factory.createControlFlow();
            cf.setFrom(srcM);
            cf.setTo(tgtM);
            if (!guard.isEmpty()) cf.setName(guard);
            IDiagramElement conn = dm.createConnector(diagram, cf, srcS, tgtS, null);
            styleConn(conn, connStyle, guard);
        }
        return false;
    }

    // ---------------------------------------------------------
    // 6. UML Timing Diagram
    // ---------------------------------------------------------
    public static boolean renderTimingDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            List<String> warnings
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> lifelines = SimpleJson.listOfMaps(spec, "lifelines");
        List<String> timeUnits = SimpleJson.listOfStrings(spec, "time_units");
        String frameName = SimpleJson.str(spec, "frame_name", SimpleJson.str(spec, "name", "Timing"));

        ITimingFrame frame = factory.createTimingFrame();
        frame.setName(frameName);
        if (timeUnits.isEmpty()) {
            timeUnits = java.util.Arrays.asList("0s", "10s", "20s", "30s", "40s");
        }
        for (String tuName : timeUnits) {
            try {
                ITimeUnit tu = frame.createTimeUnit();
                tu.setName(tuName);
            } catch (Throwable ignored) {}
        }

        int totalH = Math.max(240, 80 + lifelines.size() * 140);
        int totalW = Math.max(680, 180 + timeUnits.size() * 110);
        IShapeUIModel frameShape = (IShapeUIModel) dm.createDiagramElement(diagram, frame);
        frameShape.setBounds(50, 50, totalW, totalH);
        resetCaptionSafe(frameShape);
        modelById.put("frame", frame);
        shapeById.put("frame", frameShape);

        for (Map<String, Object> lfSpec : lifelines) {
            String id = SimpleJson.str(lfSpec, "id", SimpleJson.str(lfSpec, "name", ""));
            String name = SimpleJson.str(lfSpec, "name", "Lifeline");
            ILifeLine lf = frame.createLifeLine();
            lf.setName(name);
            UniversalModelEngine.applyMetadataAndProperties(lf, lfSpec, warnings);
            for (String stName : SimpleJson.listOfStrings(lfSpec, "states")) {
                if (stName == null || stName.trim().isEmpty()) continue;
                try {
                    IStateCondition sc = lf.createStateCondition();
                    sc.setName(stName.trim());
                } catch (Throwable ignored) {}
            }
            modelById.put(id, lf);
        }

        for (Map<String, Object> tmSpec : SimpleJson.listOfMaps(spec, "messages")) {
            String label = SimpleJson.str(tmSpec, "name", "");
            if (!label.isEmpty()) {
                try {
                    ITimeMessage tm = frame.createTimeMessage();
                    tm.setName(label);
                } catch (Throwable ignored) {}
            }
        }
        return true; // TimingFrame manages its own internal grid
    }

    // ---------------------------------------------------------
    // 7. UML Profile Diagram
    // ---------------------------------------------------------
    public static boolean renderProfileDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int connStyle,
            List<String> warnings
    ) {
        IModelElementFactory factory = IModelElementFactory.instance();
        List<Map<String, Object>> nodes = SimpleJson.listOfMaps(spec, "nodes");
        List<Map<String, Object>> rels = SimpleJson.listOfMaps(spec, "relations");
        boolean hasNesting = false;

        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String name = SimpleJson.str(n, "name", "Stereotype");
            String kind = SimpleJson.str(n, "kind", "Stereotype");

            IModelElement model;
            if ("Profile".equalsIgnoreCase(kind)) {
                IProfile prof = factory.createProfile();
                prof.setName(name);
                model = prof;
            } else if ("Metaclass".equalsIgnoreCase(kind)) {
                IClass meta = factory.createClass();
                meta.setName(name);
                UniversalModelEngine.addStereotypeSafe(meta, "metaclass");
                model = meta;
            } else {
                IClass stCls = factory.createClass();
                stCls.setName(name);
                UniversalModelEngine.addStereotypeSafe(stCls, "stereotype");
                for (String attrLine : SimpleJson.listOfStrings(n, "attributes")) {
                    if (attrLine == null || attrLine.trim().isEmpty()) continue;
                    IAttribute a = stCls.createAttribute();
                    String[] parts = attrLine.split(":", 2);
                    a.setName(parts[0].trim());
                    if (parts.length > 1) a.setType(parts[1].trim());
                }
                model = stCls;
            }
            UniversalModelEngine.applyMetadataAndProperties(model, n, warnings);
            modelById.put(id, model);
        }

        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String pid = SimpleJson.str(n, "parent_id", "");
            if (!pid.isEmpty() && !pid.equals(id) && modelById.containsKey(pid) && modelById.containsKey(id)) {
                try { modelById.get(pid).addChild(modelById.get(id)); } catch (Throwable ignored) {}
                parentById.put(id, pid);
                hasNesting = true;
            }
        }

        for (Map<String, Object> n : nodes) {
            if (!SimpleJson.str(n, "parent_id", "").isEmpty()) continue;
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, modelById.get(id));
            applyBoundsAndCaption(shape, n, 70, 60, 200, 90);
            shapeById.put(id, shape);
        }
        for (Map<String, Object> n : nodes) {
            String pid = SimpleJson.str(n, "parent_id", "");
            if (pid.isEmpty()) continue;
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, modelById.get(id));
            applyBoundsAndCaption(shape, n, 100, 160, 180, 74);
            if (shapeById.containsKey(pid)) {
                try { shapeById.get(pid).addChild(shape); } catch (Throwable ignored) {}
            }
            shapeById.put(id, shape);
        }

        for (Map<String, Object> r : rels) {
            String sId = SimpleJson.str(r, "source_id", "");
            String tId = SimpleJson.str(r, "target_id", "");
            String rType = SimpleJson.str(r, "type", "Extension");
            IModelElement srcM = modelById.get(sId);
            IModelElement tgtM = modelById.get(tId);
            IShapeUIModel srcS = shapeById.get(sId);
            IShapeUIModel tgtS = shapeById.get(tId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            if ("Generalization".equalsIgnoreCase(rType)) {
                IGeneralization gen = factory.createGeneralization();
                gen.setFrom(tgtM);
                gen.setTo(srcM);
                IDiagramElement conn = dm.createConnector(diagram, gen, tgtS, srcS, null);
                styleConn(conn, connStyle, "");
            } else {
                // Stereotype extends Metaclass
                IDependency ext = factory.createDependency();
                ext.setFrom(srcM);
                ext.setTo(tgtM);
                UniversalModelEngine.addStereotypeSafe(ext, "extend");
                IDiagramElement conn = dm.createConnector(diagram, ext, srcS, tgtS, null);
                styleConn(conn, connStyle, "<<extend>>");
            }
        }
        return hasNesting;
    }

    // ---------------------------------------------------------
    // 8. Data Flow Diagram (DFD — Yourdon / Gane & Sarson)
    // ---------------------------------------------------------
    public static boolean renderDataFlowDiagram(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            int connStyle,
            List<String> warnings
    ) {
        List<Map<String, Object>> nodes = SimpleJson.listOfMaps(spec, "nodes");
        List<Map<String, Object>> flows = SimpleJson.listOfMaps(spec, "flows");

        for (Map<String, Object> n : nodes) {
            String id = SimpleJson.str(n, "id", SimpleJson.str(n, "name", ""));
            String name = SimpleJson.str(n, "name", "Process");
            String kind = SimpleJson.str(n, "kind", "Process");
            String dfId = SimpleJson.str(n, "df_id", "");
            String location = SimpleJson.str(n, "location", "");

            String vpType = "DFProcess";
            if ("ExternalEntity".equalsIgnoreCase(kind)) {
                vpType = "DFExternalEntity";
            } else if ("DataStore".equalsIgnoreCase(kind)) {
                vpType = "DFDataStore";
                // VP automatically prepends 'D' to DFDataStore.dfId, so strip leading 'D' to prevent 'DD1'
                if (dfId.length() >= 2 && (dfId.charAt(0) == 'D' || dfId.charAt(0) == 'd') && Character.isDigit(dfId.charAt(1))) {
                    dfId = dfId.substring(1);
                }
            }

            IModelElement model = UniversalModelEngine.createModelElement(vpType, warnings);
            if (model == null) continue;
            model.setName(name);
            if (!dfId.isEmpty()) UniversalModelEngine.invokeFlexibleSetter(model, "setDfId", dfId);
            if (!location.isEmpty()) UniversalModelEngine.invokeFlexibleSetter(model, "setLocation", location);
            UniversalModelEngine.applyMetadataAndProperties(model, n, warnings);

            modelById.put(id, model);
            IShapeUIModel shape = (IShapeUIModel) dm.createDiagramElement(diagram, model);
            applyBoundsAndCaption(shape, n, 100, 100, 185, "DataStore".equalsIgnoreCase(kind) ? 56 : 84);
            shapeById.put(id, shape);
        }

        for (Map<String, Object> f : flows) {
            String sId = SimpleJson.str(f, "source_id", "");
            String tId = SimpleJson.str(f, "target_id", "");
            String label = SimpleJson.str(f, "name", "");
            boolean bidir = SimpleJson.bool(f, "bidirectional", false);
            IModelElement srcM = modelById.get(sId);
            IModelElement tgtM = modelById.get(tId);
            IShapeUIModel srcS = shapeById.get(sId);
            IShapeUIModel tgtS = shapeById.get(tId);
            if (srcM == null || tgtM == null || srcS == null || tgtS == null) continue;

            IModelElement df = UniversalModelEngine.createModelElement("DFDataFlow", warnings);
            if (df instanceof IRelationship) {
                ((IRelationship) df).setFrom(srcM);
                ((IRelationship) df).setTo(tgtM);
                if (!label.isEmpty()) df.setName(label);
                if (bidir) UniversalModelEngine.invokeFlexibleSetter(df, "setBidirectional", Boolean.TRUE);
                IDiagramElement conn = dm.createConnector(diagram, df, srcS, tgtS, null);
                styleConn(conn, connStyle, label);
            }
        }
        return true; // Preserve structured DFD 3-column coordinates + orthogonal routing
    }

    // ---------------------------------------------------------
    // Universal UML Constraints (shared across all diagrams)
    // ---------------------------------------------------------
    public static void renderConstraints(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById
    ) {
        List<Map<String, Object>> constraints = SimpleJson.listOfMaps(spec, "constraints");
        if (constraints.isEmpty()) return;
        IModelElementFactory factory = IModelElementFactory.instance();

        for (Map<String, Object> c : constraints) {
            String id = SimpleJson.str(c, "id", "");
            String expr = SimpleJson.str(c, "expression", SimpleJson.str(c, "name", ""));
            if (expr.isEmpty()) continue;

            IConstraintElement ce = factory.createConstraintElement();
            ce.setName(expr.startsWith("{") ? expr : ("{" + expr + "}"));
            IShapeUIModel cShape = (IShapeUIModel) dm.createDiagramElement(diagram, ce);
            applyBoundsAndCaption(cShape, c, 80, 20, 180, 48);
            if (!id.isEmpty()) {
                modelById.put(id, ce);
                shapeById.put(id, cShape);
            }

            for (String tid : SimpleJson.listOfStrings(c, "target_ids")) {
                IShapeUIModel tShape = shapeById.get(tid);
                IModelElement tModel = modelById.get(tid);
                if (tShape != null && tModel != null) {
                    try {
                        IAnchor anc = factory.createAnchor();
                        anc.setFrom(ce);
                        anc.setTo(tModel);
                        dm.createConnector(diagram, anc, cShape, tShape, null);
                    } catch (Throwable ignored) {}
                }
            }
        }
    }

    private static void applyBoundsAndCaption(IShapeUIModel shape, Map<String, Object> m, int dx, int dy, int dw, int dh) {
        if (shape == null) return;
        int x = SimpleJson.num(m, "x", dx);
        int y = SimpleJson.num(m, "y", dy);
        int w = SimpleJson.num(m, "w", dw);
        int h = SimpleJson.num(m, "h", dh);
        shape.setBounds(x, y, Math.max(10, w), Math.max(10, h));
        resetCaptionSafe(shape);
    }

    private static void resetCaptionSafe(IDiagramElement el) {
        if (el == null) return;
        try {
            el.setRequestResetCaption(true);
            el.setRequestResetCaptionSize(true);
        } catch (Throwable ignored) {}
    }

    private static void styleConn(IDiagramElement elem, int connStyle, String label) {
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
    }
}
