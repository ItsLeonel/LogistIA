import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.core import database
from app.main import app
from app.services import order_service, llm_service
from seed_db import seed_demo, register_user


class LogistIATest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(database, "DB_PATH", Path(self.tmp.name) / "test.db")
        self.db_patch.start()
        self.env = patch.dict(os.environ, {"LOGISTIA_API_KEY":"testing-only",
                                           "LLM_ENABLED":"false","ROUTING_PROVIDER":"LOCAL"})
        self.env.start()
        self.client = TestClient(app)
        self.client.__enter__()
        seed_demo()
        register_user("101", "cliente", "Cliente Demo", "Cumbayá")
        register_user("102", "bodega", "Bodega Demo")
        self.headers = {"X-API-Key":"testing-only"}

    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.env.stop()
        self.db_patch.stop()
        self.tmp.cleanup()

    def stock(self, sku="LAP-LEN"):
        data = self.client.get("/api/inventory", headers=self.headers).json()["inventory"]
        return next(p["stock"] for p in data if p["sku"] == sku)

    def order(self, message="Demo necesita 2 laptops Lenovo en Cumbayá urgente", key=None):
        headers = self.headers | ({"Idempotency-Key":key} if key else {})
        return self.client.post("/api/orders", json={"message":message}, headers=headers)

    def event(self, text, id=1, sender="101"):
        return self.client.post("/api/automation/telegram", headers=self.headers,
            json={"update_id":id,"sender_id":sender,"chat_id":sender,
                  "chat_type":"private","text":text})

    def test_health_and_authentication(self):
        self.assertEqual(self.client.get("/health").status_code,200)
        for path in ["/api/orders","/api/inventory","/api/automation/stock-alerts"]:
            self.assertEqual(self.client.get(path).status_code,401)

    def test_deterministic_order(self):
        r=self.order(); self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["estado"],"recibido",r.text)
        self.assertEqual(r.json()["extraction_source"],"rules")
        self.assertEqual(self.stock(),18)

    def test_retry_replays_same_order(self):
        first,second=self.order(key="one"),self.order(key="one")
        self.assertEqual(first.json()["id"],second.json()["id"])
        self.assertTrue(second.json()["replayed"])
        self.assertEqual(self.stock(),18)

    def test_idempotency_conflict(self):
        self.order(key="same")
        self.assertEqual(self.order("Demo necesita 3 laptops Lenovo en Cumbayá",key="same").status_code,409)

    def test_duplicate_lines_aggregate_stock(self):
        r=self.order("Demo necesita 12 laptops Lenovo y 12 laptops Lenovo en Cumbayá")
        self.assertEqual(r.json()["estado"],"rechazado_stock",r.text)
        self.assertEqual(self.stock(),20)

    def test_concurrent_requests_do_not_oversell(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda k:self.order("Demo necesita 15 laptops Lenovo en Cumbayá",k).json()["estado"],["a","b"]))
        self.assertCountEqual(results,["recibido","rechazado_stock"])
        self.assertEqual(self.stock(),5)

    def test_concurrent_duplicate_events(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:self.order(key="retry").json(),range(2)))
        self.assertEqual(results[0]["id"],results[1]["id"])
        self.assertEqual(self.stock(),18)

    def test_unknown_product_no_inventory_change(self):
        r=self.order("Demo necesita 2 drones industriales en Cumbayá")
        self.assertEqual(r.json()["estado"],"rechazado_stock")
        self.assertEqual(self.stock(),20)

    def test_non_order_no_write(self):
        r=self.order("Buenos días equipo")
        self.assertEqual(r.json()["estado"],"mensaje_no_pedido")
        self.assertEqual(self.client.get("/api/orders",headers=self.headers).json()["orders"],[])

    def test_missing_data(self):
        r=self.order("Demo necesita 2 laptops Lenovo")
        self.assertEqual(r.json()["estado"],"pendiente_datos")
        self.assertEqual(self.stock(),20)

    def test_failed_persistence_rolls_back_stock(self):
        with patch.object(order_service,"save_order",side_effect=RuntimeError("forced failure")):
            with self.assertRaises(RuntimeError):
                self.order()
        self.assertEqual(self.stock(),20)

    def test_llm_fallback(self):
        with patch.dict(os.environ,{"LLM_ENABLED":"true"}), patch.object(
            order_service,"extract_order_from_text",return_value={"extraction_error":"ollama_unavailable"}):
            r=self.order("Demo necesita 2 laptops Lenovo")
        self.assertEqual(r.json()["extraction_source"],"rules_fallback")
        self.assertEqual(r.json()["estado"],"pendiente_datos")
        self.assertEqual(self.stock(),20)

    def test_llm_mock_success(self):
        order={"cliente":"Demo","zona":"Cumbayá","estado":"recibido","urgencia":"media",
               "productos":[{"nombre":"Laptop Lenovo","cantidad":2,"unidad":"unidades"}]}
        with patch.dict(os.environ,{"LLM_ENABLED":"true"}), patch.object(
            llm_service,"call_ollama",return_value=json.dumps(order)):
            r=self.order("Demo necesita 2 laptops Lenovo")
        self.assertEqual(r.json()["extraction_source"],"ollama",r.text)
        self.assertEqual(self.stock(),18)

    def test_malformed_llm_json(self):
        self.assertEqual(llm_service.safe_parse_json("not json"),{"extraction_error":"invalid_json"})

    def test_telegram_customer_profile_and_replay(self):
        r=self.event("Necesito 2 laptops Lenovo")
        self.assertEqual(r.json()["status"],"recibido",r.text)
        self.assertTrue(self.event("Necesito 2 laptops Lenovo").json()["replayed"])
        self.assertEqual(self.stock(),18)

    def test_telegram_permissions(self):
        self.assertEqual(self.event("/estado").json()["status"],"denied")
        self.assertEqual(self.event("/estado",sender="102").json()["status"],"summary")
        self.assertEqual(self.event("/ayuda",sender="999").json()["status"],"denied")
        self.assertEqual(self.event("Necesito 2 laptops Lenovo",sender="102").json()["status"],"denied")

    def test_partial_rule_extraction_never_reserves_stock(self):
        r=self.order("Demo necesita 2 laptops Lenovo y -1 monitores Samsung en Cumbayá")
        self.assertEqual(r.json()["estado"],"pendiente_datos",r.text)
        self.assertEqual(self.stock(),20)

    def test_ungrounded_model_quantity(self):
        candidate={"cliente":"Demo","zona":"Cumbayá","productos":[
            {"nombre":"Laptop Lenovo","cantidad":77,"unidad":"unidades"}]}
        self.assertEqual(llm_service.normalize_order(candidate,"Demo necesita 2 laptops Lenovo"),
                         {"extraction_error":"ungrounded_quantity"})

    def test_stock_alert(self):
        r=self.client.get("/api/automation/stock-alerts",headers=self.headers)
        self.assertEqual(r.json()["alert_count"],1)
        self.assertEqual(r.json()["items"][0]["sku"],"CAB-HD")

    def test_bad_order_status(self):
        r=self.client.patch("/api/orders/999/status",json={"estado":"inventado"},headers=self.headers)
        self.assertEqual(r.status_code,422)
        r=self.client.patch("/api/orders/999/status",json={"estado":"entregado"},headers=self.headers)
        self.assertEqual(r.status_code,404)

    def test_seed_is_idempotent(self):
        self.order()
        seed_demo()
        self.assertEqual(self.stock(),18)

    def test_dispatch_uses_local_provider(self):
        r=self.order(); pid=r.json()["id"]
        self.client.patch(f"/api/orders/{pid}/status",json={"estado":"listo_para_despacho"},headers=self.headers)
        r=self.client.post("/api/dispatch/plan",headers=self.headers).json()
        self.assertEqual(r["total_orders"],1)
        self.assertEqual(r["route"]["method"],"LOCAL_MATRIX")


class WorkflowContractTest(unittest.TestCase):
    def test_exports_are_inactive_and_connected(self):
        files=[Path("n8n/workflow_logistia.json"),*Path("n8n/workflows").glob("*.json")]
        self.assertGreaterEqual(len(files),5)
        for file in files:
            workflow=json.loads(file.read_text())
            self.assertFalse(workflow["active"])
            names={n["name"] for n in workflow["nodes"]}
            for name, edges in workflow["connections"].items():
                self.assertIn(name,names)
                for branch in edges["main"]:
                    for edge in branch:
                        self.assertIn(edge["node"],names)
            for node in workflow["nodes"]:
                self.assertNotIn("credentials",node)


if __name__=="__main__":
    unittest.main()
