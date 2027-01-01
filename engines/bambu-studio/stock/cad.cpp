#include <BRep_Tool.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <Poly_Triangulation.hxx>
#include <STEPCAFControl_Reader.hxx>
#include <STEPControl_Writer.hxx>
#include <TDF_LabelSequence.hxx>
#include <TDocStd_Document.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <XCAFApp_Application.hxx>
#include <XCAFDoc_DocumentTool.hxx>
#include <XCAFDoc_ShapeTool.hxx>

#include <cstdio>

namespace {
constexpr char fixture[] = "/tmp/bambu-dependency-box.step";

bool write_box()
{
    const TopoDS_Shape box = BRepPrimAPI_MakeBox(2.0, 3.0, 5.0).Shape();
    STEPControl_Writer writer;
    return writer.Transfer(box, STEPControl_AsIs) == IFSelect_RetDone &&
        writer.Write(fixture) == IFSelect_RetDone;
}

TopoDS_Shape read_box()
{
    STEPCAFControl_Reader reader;
    if (reader.ReadFile(fixture) != IFSelect_RetDone)
        return {};
    Handle(TDocStd_Document) document;
    XCAFApp_Application::GetApplication()->NewDocument("MDTV-XCAF", document);
    if (!reader.Transfer(document))
        return {};
    auto shapes = XCAFDoc_DocumentTool::ShapeTool(document->Main());
    TDF_LabelSequence roots;
    shapes->GetFreeShapes(roots);
    return roots.Length() == 1 ? shapes->GetShape(roots.Value(1)) : TopoDS_Shape{};
}

bool mesh_box(const TopoDS_Shape &box)
{
    BRepMesh_IncrementalMesh mesh(box, 0.01);
    int faces = 0;
    int triangles = 0;
    for (TopExp_Explorer face(box, TopAbs_FACE); face.More(); face.Next()) {
        TopLoc_Location location;
        const auto tessellation = BRep_Tool::Triangulation(TopoDS::Face(face.Current()), location);
        if (tessellation.IsNull())
            return false;
        triangles += tessellation->NbTriangles();
        ++faces;
    }
    return mesh.IsDone() && faces == 6 && triangles == 12;
}
}

int main()
{
    if (!write_box())
        return 1;
    const auto box = read_box();
    if (std::remove(fixture) != 0 || box.IsNull() || !mesh_box(box))
        return 2;
    std::puts("Stock OpenCascade WASM STEP/XCAF box round-trip passed: 6 faces and 12 triangles");
}
