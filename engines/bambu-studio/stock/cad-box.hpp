#pragma once

#include <BRepPrimAPI_MakeBox.hxx>
#include <STEPControl_Writer.hxx>

inline bool write_step_box(const char *path)
{
    const TopoDS_Shape box = BRepPrimAPI_MakeBox(2.0, 3.0, 5.0).Shape();
    STEPControl_Writer writer;
    return writer.Transfer(box, STEPControl_AsIs) == IFSelect_RetDone &&
        writer.Write(path) == IFSelect_RetDone;
}
