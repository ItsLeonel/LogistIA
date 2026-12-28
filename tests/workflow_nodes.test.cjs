// Runs the exact Code node JavaScript exported in n8n with synthetic item inputs.
// Does not simulate the complete n8n runtime or make external requests.
const {readFileSync} = require('node:fs');
const {test} = require('node:test');
const assert = require('node:assert/strict');

function runNode(file, name, input) {
  const flow = JSON.parse(readFileSync(file, 'utf8'));
  const node = flow.nodes.find(n => n.name === name);
  assert.ok(node, 'missing workflow node: ' + name);
  return new Function('$input', node.parameters.jsCode)({all: () => input});
}
const telegram = 'n8n/workflow_logistia.json';
const normalize = items => runNode(telegram, 'Normalize private update', items);
const update = (message={}) => ({json:{update_id:42,message:{
  from:{id:101,is_bot:false}, chat:{id:101,type:'private'},
  text:'  Necesito 2 laptops Lenovo  ',...message
}}});

test('private Telegram updates normalize sender, chat, source and whitespace',()=> {
  assert.deepEqual(normalize([update()]),[{
    json:{update_id:42,sender_id:'101',chat_id:'101',chat_type:'private',
      text:'Necesito 2 laptops Lenovo'},pairedItem:{item:0}
  }]);
});
test('groups and channels are ignored',()=>{
  assert.deepEqual(normalize([update({chat:{id:-100,type:'group'}}),
    update({chat:{id:101,type:'channel'}})]),[]);
});
test('bot senders and mismatched chat/sender are ignored',()=>{
  assert.deepEqual(normalize([update({from:{id:101,is_bot:true}}),
    update({from:{id:999,is_bot:false}})]),[]);
});
test('invalid, empty and oversized input are filtered',()=>{
  assert.deepEqual(normalize([{json:{}},update({text:''}),update({text:'   '}),
    update({text:'x'.repeat(2001)}),update({text:null}),{json:{...update().json,update_id:-1}}]),[]);
});
test('pairedItem references the original index after filtering',()=>{
  assert.equal(normalize([{json:{}},update()])[0].pairedItem.item,1);
});
test('low-stock filter emits only actionable notifications',()=>{
  const alerts=[{json:{alert_count:0,message:'No alerts'}},{json:{alert_count:2,message:'Low'}}];
  assert.deepEqual(runNode('n8n/workflows/daily_stock_alert.json','Only when stock is low',alerts),[alerts[1]]);
});
test('error handler omits raw messages and credential-like payload data',()=>{
  const error={json:{workflow:{name:'LogistIA | Intake'},execution:{
    id:'291',error:{message:'secret-data'},data:{message:'private customer text'}
  }}};
  const [incident]=runNode('n8n/workflows/error_handler.json','Sanitize incident',[error]);
  assert.match(incident.json.message,/291/);
  assert.doesNotMatch(incident.json.message,/secret-data|private customer text/);
});
