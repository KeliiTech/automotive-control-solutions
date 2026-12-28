(() => {
  const node = (id, type, name, x, y, summary, tags = []) => ({ id, type, name, x, y, summary, tags });
  const edge = (id, source, target, relation, network, message, detail = {}) => ({ id, source, target, relation, network, message, ...detail });
  const nodes = [
    node('key', 'MODULE', 'Key / transponder', 72, 86, 'Presents an authorized credential to the security path.', ['security', 'input']),
    node('bcm', 'MODULE', 'BCM', 255, 190, 'Body controller that coordinates body inputs, start requests, and gateway access.', ['body', 'security']),
    node('immobilizer', 'MODULE', 'Immobilizer / PATS', 72, 286, 'Security function that validates a key and participates in start authorization.', ['security']),
    node('pcm', 'MODULE', 'PCM / ECM', 520, 142, 'Powertrain controller: executes strategy, uses calibration, and drives engine outputs.', ['powertrain']),
    node('tcm', 'MODULE', 'TCM', 770, 102, 'Transmission controller; implementation and network ownership vary by platform.', ['powertrain']),
    node('abs', 'MODULE', 'ABS', 770, 242, 'Brake and stability controller; often publishes wheel-speed information.', ['chassis']),
    node('steering', 'MODULE', 'Steering module', 520, 338, 'Steering control and assist functions; network details are platform-specific.', ['chassis']),
    node('ipc', 'MODULE', 'IPC / Cluster', 1000, 160, 'Displays values, many of which are measured elsewhere and received over a network.', ['display']),
    node('hvac', 'MODULE', 'HVAC', 1000, 330, 'Climate controller, commonly using local LIN devices and a vehicle network uplink.', ['body', 'lin']),
    node('rcm', 'MODULE', 'Airbag / RCM', 300, 410, 'Restraint controller. It is shown as a generic example, not a universal topology.', ['safety']),
    node('gateway', 'MODULE', 'Gateway', 520, 242, 'Routes traffic between network domains when the vehicle architecture uses one.', ['routing']),
    node('dlc', 'MODULE', 'DLC / OBD-II', 300, 64, 'Physical diagnostic connector; pinout and accessible networks depend on the vehicle.', ['diagnostics']),
    node('scan', 'MODULE', 'Scan tool / J2534', 72, 420, 'Tester-side tool for authorized read, diagnosis, configuration, or programming workflows.', ['diagnostics']),
  ];
  const edges = [
    edge('e-key-imm', 'key', 'immobilizer', 'presents_credential', 'direct digital / RF example', 'Key data', {arbitrationId: 'n/a', service: 'n/a'}),
    edge('e-imm-bcm', 'immobilizer', 'bcm', 'validated_by', 'direct / LIN example', 'Key_Validated', {payload: '01', interpretation: 'Teaching flag: authorized'}),
    edge('e-bcm-pcm', 'bcm', 'pcm', 'sends', 'CAN-HS example', 'Start_Request / Start_Authorization', {arbitrationId: '0x200 (synthetic)', service: 'n/a', payload: '01'}),
    edge('e-pcm-tcm', 'pcm', 'tcm', 'communicates_via', 'CAN-HS example', 'Torque_Request / Torque_Status', {arbitrationId: '0x180 (synthetic)', payload: '01 2C', byteOffset: '0', byteOrder: 'big endian', scale: '1'}),
    edge('e-pcm-gw', 'pcm', 'gateway', 'connected_via', 'CAN-HS example', 'Powertrain data', {arbitrationId: '0x120 (synthetic)'}),
    edge('e-gw-abs', 'gateway', 'abs', 'routes_to', 'CAN-FD example', 'Vehicle dynamics data', {arbitrationId: '0x2A0 (synthetic)'}),
    edge('e-gw-ipc', 'gateway', 'ipc', 'routes_to', 'CAN-HS example', 'RPM / warning / status', {arbitrationId: '0x300 (synthetic)'}),
    edge('e-abs-ipc', 'abs', 'ipc', 'sends', 'CAN-HS example', 'Wheel speed / warning status', {arbitrationId: '0x250 (synthetic)'}),
    edge('e-bcm-hvac', 'bcm', 'hvac', 'connected_via', 'CAN-HS example', 'Climate requests', {arbitrationId: '0x410 (synthetic)'}),
    edge('e-hvac', 'hvac', 'hvac', 'local_devices', 'LIN example', 'Blower / flap commands', {arbitrationId: 'n/a'}),
    edge('e-steer-gw', 'steering', 'gateway', 'connected_via', 'CAN-FD example', 'Steering status', {arbitrationId: '0x2D0 (synthetic)'}),
    edge('e-rcm-gw', 'rcm', 'gateway', 'connected_via', 'CAN-HS example', 'Restraint status', {arbitrationId: '0x510 (synthetic)'}),
    edge('e-scan-dlc', 'scan', 'dlc', 'diagnostic_communication', 'ISO 15765 / DoCAN example', 'Diagnostic request', {service: '0x22 ReadDataByIdentifier'}),
    edge('e-dlc-gw', 'dlc', 'gateway', 'gateway_routed', 'CAN / Ethernet DoIP example', 'Diagnostic request', {service: '0x22 ReadDataByIdentifier'}),
    edge('e-dlc-pcm', 'dlc', 'pcm', 'diagnostic_communication', 'DoCAN example', 'ECU diagnostic session', {service: '0x10 DiagnosticSessionControl'}),
  ];
  const traces = [
    {id:'start', name:'Engine Start Authorization', lesson:'Immobilizer lesson', steps:[
      ['Ignition/start input','BCM','physical input / configuration','The body controller observes a start request; exact ownership varies.'],
      ['Key/transponder validation','Immobilizer / PATS','security data / firmware logic','Credential validation is represented educationally; this is not a bypass recipe.'],
      ['Network authorization','BCM','CAN-HS example','A synthetic Start_Authorization message illustrates the relationship.'],
      ['PCM authorization','PCM / ECM','application strategy + configuration','The PCM decides whether enabling conditions are satisfied.'],
      ['Starter/fuel/injection enable','PCM / ECM','output driver + calibrated strategy','The final physical result depends on hardware, strategy, and calibration.']
    ]},
    {id:'vin', name:'VIN Read', lesson:'UDS lesson', steps:[
      ['Tester request','Scan tool / J2534','0x22 ReadDataByIdentifier','Requesting a DID is a diagnostic interaction, not a raw memory dump.'],
      ['DLC and route','DLC / OBD-II','DoCAN or DoIP example','A gateway may route the request; not every vehicle exposes the same path.'],
      ['Target ECU','PCM / ECM','diagnostic services','The target module owns or reports the identifier.'],
      ['DID response','PCM / ECM','F190 example','F190 is a common teaching example for VIN, but implementation/access rules vary.'],
      ['ASCII / hex decode','Scan tool / J2534','payload interpretation','Payload bytes become text only under the selected representation.']
    ]},
    {id:'read-dtc', name:'Read DTC', lesson:'UDS lesson', steps:[
      ['Tester request','Scan tool / J2534','0x19 ReadDTCInformation','The service requests diagnostic records from a target ECU.'],
      ['Target module','Gateway','gateway-routed example','A gateway may route, filter, or require addressing.'],
      ['DTC data','PCM / ECM','DTC + status byte','The status byte describes reporting state; it is not the repair itself.'],
      ['Decoded result','Scan tool / J2534','DTC interpretation','Names and supplemental data are platform/tool dependent.']
    ]},
    {id:'clear-dtc', name:'Clear DTC', lesson:'UDS lesson', steps:[
      ['Tester request','Scan tool / J2534','0x14 ClearDiagnosticInformation','Clearing is an authorized diagnostic action in the simulator only.'],
      ['Target module','PCM / ECM','diagnostic service','The module validates session/conditions and changes diagnostic storage state.'],
      ['Result','PCM / ECM','persistent diagnostic records','Clearing does not repair a fault, rewrite calibration, or guarantee the monitor will remain clear.']
    ]},
    {id:'reflash', name:'Programming / Reflash', lesson:'Programming lesson', steps:[
      ['Programming tool','Scan tool / J2534','authorized programming path','The simulator shows sequence concepts, not security bypasses or real payloads.'],
      ['Diagnostic session','PCM / ECM','0x10 programming session','Session transition may require prerequisites.'],
      ['Security access','PCM / ECM','0x27 concept','Challenge/response is shown conceptually; no secret calculation or bypass is provided.'],
      ['Bootloader','PCM / ECM','bootloader region','The bootloader accepts and verifies a permitted programming transaction.'],
      ['Erase / transfer / verify','PCM / ECM','0x34/0x36/verification concepts','Regions, checks, and failure handling are platform-specific.'],
      ['Reset','PCM / ECM','0x11 ECU Reset','A reset returns the controller toward its application state.']
    ]},
    {id:'config', name:'Configuration / As-Built', lesson:'Configuration lesson', steps:[
      ['Tool request','Scan tool / J2534','authorized configuration workflow','The tool reads or writes supported configuration identifiers.'],
      ['Module validation','BCM','configuration + checksum example','Validation rules are manufacturer-specific.'],
      ['Persistent storage','BCM','EEPROM/NVRAM concept','A persistent block is not the same thing as executable firmware.']
    ]},
    {id:'sensor-actuator', name:'Sensor-to-Actuator', lesson:'Firmware structure lesson', steps:[
      ['Crank / sensor signal','PCM / ECM','direct analog/digital input','The electrical signal enters an input circuit.'],
      ['Signal conditioning','PCM / ECM','input processing','Filtering, edge detection, and conversion produce a firmware variable.'],
      ['Application logic','PCM / ECM','strategy + calibration','Code and calibration combine to decide a control action.'],
      ['Output driver / network','PCM / ECM','driver or CAN message','The result may be a local driver action or a network command.'],
      ['Actuator / display','IPC / Cluster','network data / displayed value','A displayed value can be downstream from the measurement owner.']
    ]}
  ];
  const commands = [
    {id:'10', name:'Diagnostic Session Control', request:'10 03', positive:'50 03', negative:'7F 10 xx', explain:['10 = service byte','03 = extended diagnostic session parameter','50 = positive response (service + 0x40)','xx = negative-response code placeholder']},
    {id:'3E', name:'Tester Present', request:'3E 00', positive:'7E 00', negative:'7F 3E xx', explain:['3E = keep-alive service','00 = suppress-positive-response bit not set','7E = positive response service','xx = negative-response code placeholder']},
    {id:'22', name:'ReadDataByIdentifier', request:'22 F1 90', positive:'62 F1 90 [payload]', negative:'7F 22 xx', explain:['22 = read-data service','F1 90 = teaching DID example for VIN','62 = positive response service','payload = returned bytes; ownership/access vary']},
    {id:'19', name:'ReadDTCInformation', request:'19 02 FF', positive:'59 02 [DTC data]', negative:'7F 19 xx', explain:['19 = DTC information service','02 FF = subfunction and status mask example','59 = positive response service','DTC data = encoded records, not a repair instruction']},
    {id:'11', name:'ECU Reset', request:'11 01', positive:'51 01', negative:'7F 11 xx', explain:['11 = reset service','01 = hard-reset example parameter','51 = positive response service','Reset effects depend on controller design']},
    {id:'27', name:'SecurityAccess concepts', request:'27 [level]', positive:'67 [level] [seed/key concept]', negative:'7F 27 xx', explain:['27 = security access service','level = platform-specific access level','67 = positive response service','No real secret, key derivation, or bypass is provided']},
    {id:'34', name:'RequestDownload concepts', request:'34 [format] [address/length]', positive:'74 [parameters]', negative:'7F 34 xx', explain:['34 = request-download service','address/length are programming metadata','74 = positive response service','Only authorized simulator concepts are shown']},
    {id:'36', name:'TransferData concepts', request:'36 [block] [data]', positive:'76 [block]', negative:'7F 36 xx', explain:['36 = transfer-data service','block identifies a transfer chunk','76 = positive response service','Payload is intentionally synthetic']}
  ];
  const comparisons = {
    VIN: [
      {platform:'Platform A (teaching)', standard:'UDS service concept', module:'PCM / ECM', service:'0x22', identifier:'F190 (common teaching example)', data:'ASCII VIN bytes in a response; exact access and routing vary.'},
      {platform:'Platform B (teaching)', standard:'UDS over DoIP concept', module:'Gateway → target ECU', service:'0x22', identifier:'Manufacturer-defined DID example', data:'Same logical function, different route and DID ownership.'},
      {platform:'Platform C (teaching)', standard:'Legacy diagnostic concept', module:'BCM or cluster example', service:'Manufacturer-specific', identifier:'Local identifier example', data:'Legacy transport and encoding may differ; do not generalize.'}
    ],
    'immobilizer authorization': [
      {platform:'Platform A (teaching)', standard:'Security function concept', module:'Immobilizer + BCM', service:'Not necessarily a public diagnostic service', identifier:'Manufacturer-specific', data:'Authorization state may be networked to PCM.'},
      {platform:'Platform B (teaching)', standard:'Security function concept', module:'Integrated body controller', service:'Manufacturer-specific', identifier:'Configuration/security records', data:'Key validation and authorization may be combined.'},
      {platform:'Platform C (teaching)', standard:'Security function concept', module:'Separate security module', service:'Authorized programming workflow', identifier:'Platform-specific', data:'Topology and persistent records differ by generation.'}
    ],
    'coolant temperature': [
      {platform:'Platform A (teaching)', standard:'Signal meaning, not wire format', module:'PCM / ECM', service:'0x22 example', identifier:'Manufacturer-defined DID', data:'Local sensor measurement → calibrated variable → CAN broadcast.'},
      {platform:'Platform B (teaching)', standard:'Signal meaning, not wire format', module:'PCM / ECM', service:'CAN signal', identifier:'Arbitration ID + bit field', data:'Scaling and byte order are platform-specific.'},
      {platform:'Platform C (teaching)', standard:'Display behavior concept', module:'IPC / Cluster', service:'Network consumer', identifier:'Received message signal', data:'Cluster displays a value it may not measure locally.'}
    ],
    'DTC retrieval': [
      {platform:'Platform A (teaching)', standard:'UDS 0x19 concept', module:'Target ECU', service:'0x19', identifier:'Subfunction/status mask', data:'DTC records plus status byte.'},
      {platform:'Platform B (teaching)', standard:'Legacy diagnostic concept', module:'Target ECU', service:'Manufacturer-specific', identifier:'Local mode/identifier', data:'Encoding and transport differ.'},
      {platform:'Platform C (teaching)', standard:'Gateway-mediated diagnostic concept', module:'Gateway → target ECU', service:'0x19 concept', identifier:'Addressing/routing metadata', data:'Route and access policy add another layer.'}
    ]
  };
  const memoryRegions = [
    {id:'boot', name:'Bootloader', start:0x00000000, end:0x00007FFF, kind:'firmware', label:'Simplified teaching example'},
    {id:'app', name:'Application / strategy', start:0x00008000, end:0x0007FFFF, kind:'firmware', label:'Simplified teaching example'},
    {id:'cal', name:'Calibration', start:0x00080000, end:0x0009FFFF, kind:'calibration', label:'Simplified teaching example'},
    {id:'config', name:'Configuration', start:0x000A0000, end:0x000A7FFF, kind:'configuration', label:'Simplified teaching example'},
    {id:'nvram', name:'EEPROM / NVRAM', start:0x000A8000, end:0x000ABFFF, kind:'persistent', label:'Simplified teaching example'},
    {id:'reserved', name:'Reserved / unmapped', start:0x000AC000, end:0x000FFFFF, kind:'reserved', label:'Simplified teaching example'}
  ];
  const questions = [
    'Which module originally owns this information?',
    'Which module merely displays it?',
    'Is the value measured locally or received over CAN?',
    'Does the scan tool communicate directly with the ECU or through a gateway?',
    'Is this firmware logic, calibration, configuration, or network data?',
    'Is the identifier standardized or manufacturer-specific?',
    'Is this value volatile or persistent?',
    'What happens if this module stops transmitting?'
  ];
  const lessonLinks = [
    {label:'Hexadecimal lesson', action:'inspector'}, {label:'Endianness lesson', action:'inspector'},
    {label:'Address mapping lesson', action:'memory'}, {label:'CAN lesson', action:'map'},
    {label:'UDS lesson', action:'commands'}, {label:'Firmware structure lesson', action:'module'},
    {label:'Immobilizer lesson', action:'trace'}
  ];
  globalThis.SystemMapData = {nodes, edges, traces, commands, comparisons, memoryRegions, questions, lessonLinks,
    types:['MODULE','NETWORK','FUNCTION','MESSAGE','PROTOCOL','DIAGNOSTIC SERVICE','IDENTIFIER','MEMORY REGION','SIGNAL','FIRMWARE COMPONENT','PLATFORM','LESSON']};
})();
