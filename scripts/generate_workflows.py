"""Generate portable n8n exports. No credential IDs, tokens or personal data."""
import json
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NS = uuid.UUID("9d7b72eb-a8f0-4fb0-a1a4-afdd88f9e70f")


def node(name, kind, version, pos, params, **extra):
    return {"name": name, "id": str(uuid.uuid5(NS, name)), "type": "n8n-nodes-base." + kind,
            "typeVersion": version, "position": pos, "parameters": params, **extra}


def workflow(name, nodes, edges):
    return {"name": name, "active": False, "nodes": nodes,
            "connections": {a: {"main": [[{"node": b, "type": "main", "index": 0}]]}
                            for a, b in edges},
            "settings": {"executionOrder": "v1", "saveDataSuccessExecution": "none",
                         "saveDataErrorExecution": "none", "saveManualExecutions": False},
            "pinData": {}, "tags": []}


def http(name, pos, path, method="GET"):
    params = {"url": "http://api:8000" + path, "method": method,
              "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
              "options": {"timeout": 45000}}
    if method == "POST":
        params.update(sendBody=True, specifyBody="json", jsonBody="={{ JSON.stringify($json) }}")
    return node(name, "httpRequest", 4.2, pos, params, retryOnFail=True,
                maxTries=2, waitBetweenTries=1200)


NORMALIZE = """// Drop non-text updates, groups, channels, bot senders and invalid IDs.
return $input.all().flatMap(({json:u}, index) => {
  const m = u.message;
  if (!m || m.chat?.type !== 'private' || m.from?.is_bot ||
      typeof m.text !== 'string' || !m.text.trim() || m.text.length > 2000 ||
      !Number.isSafeInteger(u.update_id) || u.update_id < 0 ||
      !Number.isSafeInteger(m.from?.id) || m.from.id <= 0 ||
      m.from?.id !== m.chat?.id) return [];
  return [{json:{update_id:u.update_id,sender_id:String(m.from.id),
    chat_id:String(m.chat.id),chat_type:'private',text:m.text.trim()},pairedItem:{item:index}}];
});"""
telegram = workflow("LogistIA | Telegram order intake", [
    node("Telegram Trigger", "telegramTrigger", 1.2, [0,0], {"updates":["message"],"additionalFields":{}},
         webhookId=str(uuid.uuid5(NS,"telegram-webhook"))),
    node("Normalize private update", "code", 2, [240,0], {"jsCode":NORMALIZE}),
    http("Process authenticated event", [480,0], "/api/automation/telegram", "POST"),
    node("Reply to sender", "telegram", 1.2, [740,0], {
        "chatId":"={{ $('Normalize private update').item.json.chat_id }}",
        "text":"={{ $json.reply }}","additionalFields":{"appendAttribution":False}}),
], [("Telegram Trigger","Normalize private update"),
    ("Normalize private update","Process authenticated event"),
    ("Process authenticated event","Reply to sender")])

stock = workflow("LogistIA | Daily low-stock alert", [
    node("Daily 08 Quito", "scheduleTrigger", 1.2, [0,0], {
        "rule":{"interval":[{"field":"cronExpression","expression":"0 8 * * *"}]}}),
    http("Fetch stock alerts", [240,0], "/api/automation/stock-alerts"),
    node("Only when stock is low", "code", 2, [480,0], {
        "jsCode":"return $input.all().filter(i => i.json.alert_count > 0);"}),
    node("Notify warehouse", "telegram", 1.2, [720,0], {
        "chatId":"REPLACE_WITH_WAREHOUSE_PRIVATE_CHAT_ID",
        "text":"={{ $json.message }}","additionalFields":{"appendAttribution":False}}),
], [("Daily 08 Quito","Fetch stock alerts"),("Fetch stock alerts","Only when stock is low"),
    ("Only when stock is low","Notify warehouse")])
stock["settings"]["timezone"]="America/Guayaquil"

error = workflow("LogistIA | Automation error handler", [
    node("Error Trigger","errorTrigger",1,[0,0],{}),
    node("Sanitize incident","code",2,[240,0],{
        "jsCode":"""return $input.all().map(({json:e}) => ({json:{
  message:'LogistIA: workflow failure. Workflow: '+(e.workflow?.name || 'unknown')+
    '. Execution: '+(e.execution?.id || 'unknown')+'. Review n8n securely.'
}}));"""}),
    node("Notify operator","telegram",1.2,[480,0],{
        "chatId":"REPLACE_WITH_OPERATOR_PRIVATE_CHAT_ID","text":"={{ $json.message }}",
        "additionalFields":{"appendAttribution":False}}),
], [("Error Trigger","Sanitize incident"),("Sanitize incident","Notify operator")])

demo = workflow("LogistIA | Manual API demo", [
    node("Run demo","manualTrigger",1,[0,0],{}),
    node("Synthetic order","code",2,[240,0],{"jsCode":
        "return [{json:{message:'DemoTech necesita 2 laptops Lenovo en Cumbayá urgente'}}];"}),
    http("Create demo order",[480,0],"/api/orders","POST"),
], [("Run demo","Synthetic order"),("Synthetic order","Create demo order")])
# Manual demo intentionally creates one new order per manual invocation; no automatic retry.
demo["nodes"][-1].pop("retryOnFail"); demo["nodes"][-1].pop("maxTries"); demo["nodes"][-1].pop("waitBetweenTries")

for path, content in {
    "n8n/workflow_logistia.json":telegram,
    "n8n/workflows/daily_stock_alert.json":stock,
    "n8n/workflows/error_handler.json":error,
    "n8n/workflows/manual_demo.json":demo,
}.items():
    (ROOT/path).write_text(json.dumps(content, ensure_ascii=False, indent=2)+"\n")
