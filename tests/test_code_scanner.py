from core.code_scanner import scan_codebase_to_spec


def test_scan_python_and_sql(tmp_path):
    (tmp_path / "models.py").write_text(
        "class BaseEntity:\n"
        "    id: int\n\n"
        "class Invoice(BaseEntity):\n"
        "    total: float\n"
        "    def mark_paid(self) -> bool:\n"
        "        return True\n",
        encoding="utf-8",
    )
    (tmp_path / "schema.sql").write_text(
        "CREATE TABLE customers (\n"
        "    id INT PRIMARY KEY,\n"
        "    name VARCHAR(120) NOT NULL\n"
        ");\n"
        "CREATE TABLE invoices (\n"
        "    id INT PRIMARY KEY,\n"
        "    customer_id INT NOT NULL REFERENCES customers(id),\n"
        "    total NUMERIC(15, 2) NOT NULL\n"
        ");\n",
        encoding="utf-8",
    )

    cls_spec, _ = scan_codebase_to_spec(str(tmp_path), diagram_type="class")
    class_names = {c["name"] for c in cls_spec["classes"]}
    assert {"BaseEntity", "Invoice"} <= class_names

    erd_spec, _ = scan_codebase_to_spec(str(tmp_path), diagram_type="erd")
    table_names = {e["name"] for e in erd_spec["entities"]}
    assert {"customers", "invoices"} <= table_names
    assert erd_spec["relations"]


def test_scan_csharp_and_prisma(tmp_path):
    (tmp_path / "UserService.cs").write_text(
        "namespace App.Services {\n"
        "  public interface IUserRepo { }\n"
        "  public class UserService : IUserRepo {\n"
        "    public string Name { get; set; }\n"
        "    public void Sync(int id) { }\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    (tmp_path / "schema.prisma").write_text(
        "model User {\n"
        "  id Int @id\n"
        "  email String @unique\n"
        "  posts Post[]\n"
        "}\n"
        "model Post {\n"
        "  id Int @id\n"
        "  userId Int\n"
        "  user User @relation(fields: [userId], references: [id])\n"
        "}\n",
        encoding="utf-8",
    )

    cls_spec, _ = scan_codebase_to_spec(str(tmp_path), diagram_type="class")
    assert any(c["name"] == "UserService" for c in cls_spec["classes"])

    erd_spec, _ = scan_codebase_to_spec(str(tmp_path), diagram_type="erd")
    assert {e["name"] for e in erd_spec["entities"]} >= {"User", "Post"}
