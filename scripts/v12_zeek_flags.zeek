@load base/protocols/conn

module V12Flags;

export {
    redef record Conn::Info += {
        fin_cnt: count &log &default=0;
        syn_cnt: count &log &default=0;
        rst_cnt: count &log &default=0;
        ack_cnt: count &log &default=0;
    };
}

global fin_map: table[string] of count &default=0;
global syn_map: table[string] of count &default=0;
global rst_map: table[string] of count &default=0;
global ack_map: table[string] of count &default=0;

event tcp_packet(c: connection, is_orig: bool, flags: string, seq: count, ack: count, len: count, payload: string) {
    local u = c$uid;
    if ( "F" in flags ) ++fin_map[u];
    if ( "S" in flags ) ++syn_map[u];
    if ( "R" in flags ) ++rst_map[u];
    if ( "A" in flags ) ++ack_map[u];
}

event connection_state_remove(c: connection) &priority=0 {
    local u = c$uid;
    if ( u in fin_map ) { c$conn$fin_cnt = fin_map[u]; delete fin_map[u]; }
    if ( u in syn_map ) { c$conn$syn_cnt = syn_map[u]; delete syn_map[u]; }
    if ( u in rst_map ) { c$conn$rst_cnt = rst_map[u]; delete rst_map[u]; }
    if ( u in ack_map ) { c$conn$ack_cnt = ack_map[u]; delete ack_map[u]; }
}
