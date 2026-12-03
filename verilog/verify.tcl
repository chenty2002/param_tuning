# Each suite is a separate Jasper design and has its own assumptions.
source job.tcl
analyze -sv12 {*}$flags $rtl {*}$helpers {*}$sources
if {$window ne ""} {analyze -sv12 {*}$flags $window}
elaborate -top VerifyTop -bbox_a 65536
clock clock
reset reset
if {$symbolic_probe} {
    stopat -reset traffic.watched.choice
    stopat traffic.watched.choice
}
if {$window ne "" && [llength [lsearch -all -inline -glob [get_property_list] *ram.mem_0_ext.window_instance_read]] != 1} {
    error "window RAM was not elaborated at the physical RAM instance"
}
set_engine_threads $threads
set_proofgrid_per_engine_max_jobs 1
set_engine_mode $engines
set_prove_time_limit ${seconds}s
set targets {}
foreach prop [get_property_list] {
    set name [lindex [split $prop :] end]
    if {$suite eq "core" && [string match "VerifyTop.param_*" $name] && $name ni $names} {
        error "generated parameter property outside the core manifest: $name"
    }
    if {$name in $names} {lappend targets $prop}
}
if {[llength $targets] != [llength $names]} {error "missing or duplicate required properties"}
set result [prove -property $targets]
if {$suite eq "bus"} {
    foreach p $targets {
        if {[string match *.bh_six_source_burst $p] && [dict get [get_property_info $p] status] eq "undetermined"} {
            prove -property $p -engine_mode {Ht B N} -time_limit 30s
        }
    }
}
set f [open states.tsv w]
puts $f "prove_result\t$result"
file mkdir waves
foreach prop $targets {
    set i [get_property_info $prop]
    set name [dict get $i name]
    set state [dict get $i status]
    puts $f "$name\t[dict get $i command]\t$state\t[dict get $i run_status]\t[dict get $i trace_length]"
    if {$state in {cex ar_cex covered}} {
        set mode [expr {$state eq "covered" ? "-cover" : "-violation"}]
        visualize $mode -property $prop -new_window $name -batch
        visualize -save -vcd waves/$name.vcd -window $name -force
    }
}
close $f
puts PARAM_SUITE_COMPLETE
exit
