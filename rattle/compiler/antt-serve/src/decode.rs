// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Made by compiler/antt-wire/generate.py from functions.txt. Don't edit it.
//!
//! The bytes are untrusted: whatever doesn't read as a whole call is `Malformed`, and
//! the server ends without an answer.

use super::antt_facade;
use super::wire::{Malformed, Reader, Table, Writer};

#[derive(Default)]
pub struct State {
    path_table: Table<antt_facade::Path>,
    term_table: Table<antt_facade::Term>,
    level_table: Table<antt_facade::Level>,
    levels_table: Table<antt_facade::Levels>,
    signature_table: Table<antt_facade::Signature>,
    packer_table: Table<antt_facade::Packer>,
    module_table: Table<antt_facade::Module>,
    parts_table: Table<antt_facade::Parts>,
    files_table: Table<antt_facade::Files>,
    project_table: Table<antt_facade::Project>,
    fingerprint_table: Table<antt_facade::Fingerprint>,
    names_table: Table<antt_facade::Names>,
    product_table: Table<antt_facade::Product>,
    parsed_table: Table<antt_facade::Parsed>,
    report_table: Table<antt_facade::Report>,
    error_table: Table<antt_facade::Error>,
}

/// Reads one call and makes it.
#[allow(clippy::too_many_lines)]
pub fn call(input: &mut Reader<'_>, state: &mut State, reply: &mut Writer) -> Result<(), Malformed> {
    match input.u8()? {
        // new_path
        0 => {
            let result = input.u32()?;
            let made = antt_facade::Path::default();
            state.path_table.put(result, made)?;
        }
        // push_name
        1 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Path::push(state.path_table.get_mut(a0)?, a1);
        }
        // universe
        2 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let made = antt_facade::Term::Universe(a0);
            state.term_table.put(result, made)?;
        }
        // universe_above_level
        3 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let made = antt_facade::Term::UniverseAboveLevel(a0);
            state.term_table.put(result, made)?;
        }
        // universe_at
        4 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let a0 = state.level_table.take(a0)?;
            let made = antt_facade::Term::UniverseAt(a0);
            state.term_table.put(result, made)?;
        }
        // number_of_level
        5 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let a0 = state.level_table.take(a0)?;
            let made = antt_facade::Term::LevelNumber(a0);
            state.term_table.put(result, made)?;
        }
        // global_at
        6 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            let a2 = input.u32()?;
            let result = input.u32()?;
            let a0 = state.path_table.take(a0)?;
            let a2 = state.levels_table.take(a2)?;
            let made = antt_facade::Term::global_at(a0, a1, a2);
            state.term_table.put(result, made)?;
        }
        // universe_of_body
        7 => {
            let result = input.u32()?;
            let made = antt_facade::Term::universe_of_body();
            state.term_table.put(result, made)?;
        }
        // own_universe
        8 => {
            let result = input.u32()?;
            let made = antt_facade::Term::own_universe();
            state.term_table.put(result, made)?;
        }
        // universe_above_both_levels
        9 => {
            let result = input.u32()?;
            let made = antt_facade::Term::universe_above_both_levels();
            state.term_table.put(result, made)?;
        }
        // snippet
        10 => {
            let a0 = input.text()?;
            let a1 = input.usize()?;
            let a2 = input.u32()?;
            let a3 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::Term::snippet(a0, a1, a2, a3);
            state.term_table.put(result, made)?;
        }
        // level_number
        11 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let made = antt_facade::Level::number(a0);
            state.level_table.put(result, made)?;
        }
        // blank_level
        12 => {
            let result = input.u32()?;
            let made = antt_facade::Level::blank();
            state.level_table.put(result, made)?;
        }
        // raise_to_logic
        13 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            antt_facade::Level::raise_to_logic(state.level_table.get_mut(a0)?, a1);
        }
        // raise_to_further
        14 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.u32()?;
            antt_facade::Level::raise_to_further(state.level_table.get_mut(a0)?, a1, a2);
        }
        // new_levels
        15 => {
            let result = input.u32()?;
            let made = antt_facade::Levels::default();
            state.levels_table.put(result, made)?;
        }
        // push_level
        16 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a1 = state.level_table.take(a1)?;
            antt_facade::Levels::push(state.levels_table.get_mut(a0)?, a1);
        }
        // signature_above
        17 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let a0 = state.level_table.take(a0)?;
            let made = antt_facade::Signature::above(a0);
            state.signature_table.put(result, made)?;
        }
        // push_parameter
        18 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            let a2 = input.u64()?;
            let a3 = input.u32()?;
            let a3 = state.level_table.take(a3)?;
            antt_facade::Signature::push(state.signature_table.get_mut(a0)?, a1, a2, a3);
        }
        // make_optional
        19 => {
            let a0 = input.u32()?;
            antt_facade::Signature::make_optional(state.signature_table.get_mut(a0)?);
        }
        // leave_out_level
        20 => {
            let a0 = input.u32()?;
            antt_facade::Signature::leave_out_level(state.signature_table.get_mut(a0)?);
        }
        // allow_empty
        21 => {
            let a0 = input.u32()?;
            antt_facade::Signature::allow_empty(state.signature_table.get_mut(a0)?);
        }
        // leave_out_instance
        22 => {
            let a0 = input.u32()?;
            antt_facade::Signature::leave_out_instance(state.signature_table.get_mut(a0)?);
        }
        // packer_of
        23 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let made = antt_facade::Packer::of(state.module_table.get(a0)?);
            state.packer_table.put(result, made)?;
        }
        // push_word
        24 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Packer::push_word(state.packer_table.get_mut(a0)?, a1);
        }
        // push_node
        25 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a1 = state.term_table.take(a1)?;
            antt_facade::Packer::push(state.packer_table.get_mut(a0)?, a1);
        }
        // finish
        26 => {
            let a0 = input.u32()?;
            antt_facade::Packer::finish(state.packer_table.get_mut(a0)?);
        }
        // global
        27 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Packer::global(state.packer_table.get_mut(a0)?, a1);
        }
        // innermost
        28 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            antt_facade::Packer::innermost(state.packer_table.get_mut(a0)?, a1);
        }
        // local
        29 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            antt_facade::Packer::local(state.packer_table.get_mut(a0)?, a1);
        }
        // number
        30 => {
            let a0 = input.u32()?;
            let a1 = input.u64()?;
            let a2 = input.u64()?;
            antt_facade::Packer::number(state.packer_table.get_mut(a0)?, a1, a2);
        }
        // variable
        31 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Packer::variable(state.packer_table.get_mut(a0)?, a1);
        }
        // apply
        32 => {
            let a0 = input.u32()?;
            antt_facade::Packer::apply(state.packer_table.get_mut(a0)?);
        }
        // lambda
        33 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Packer::lambda(state.packer_table.get_mut(a0)?, a1);
        }
        // pi
        34 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Packer::pi(state.packer_table.get_mut(a0)?, a1);
        }
        // record_type
        35 => {
            let a0 = input.u32()?;
            antt_facade::Packer::record_type(state.packer_table.get_mut(a0)?);
        }
        // let_instance
        36 => {
            let a0 = input.u32()?;
            antt_facade::Packer::let_instance(state.packer_table.get_mut(a0)?);
        }
        // let_in
        37 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Packer::let_in(state.packer_table.get_mut(a0)?, a1);
        }
        // telescope
        38 => {
            let a0 = input.u32()?;
            antt_facade::Packer::telescope(state.packer_table.get_mut(a0)?);
        }
        // record_value
        39 => {
            let a0 = input.u32()?;
            antt_facade::Packer::record(state.packer_table.get_mut(a0)?);
        }
        // project_field
        40 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Packer::project(state.packer_table.get_mut(a0)?, a1);
        }
        // or_else
        41 => {
            let a0 = input.u32()?;
            antt_facade::Packer::or_else(state.packer_table.get_mut(a0)?);
        }
        // pair
        42 => {
            let a0 = input.u32()?;
            antt_facade::Packer::pair(state.packer_table.get_mut(a0)?);
        }
        // instance_pi
        43 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Packer::instance_pi(state.packer_table.get_mut(a0)?, a1);
        }
        // opened_field
        44 => {
            let a0 = input.u32()?;
            antt_facade::Packer::opened(state.packer_table.get_mut(a0)?);
        }
        // tactic
        45 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Packer::tactic(state.packer_table.get_mut(a0)?, a1);
        }
        // cases
        46 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            antt_facade::Packer::cases(state.packer_table.get_mut(a0)?, a1);
        }
        // declared
        47 => {
            let a0 = input.u32()?;
            antt_facade::Packer::declared(state.packer_table.get_mut(a0)?);
        }
        // data_type
        48 => {
            let a0 = input.u32()?;
            antt_facade::Packer::data(state.packer_table.get_mut(a0)?);
        }
        // new_module
        49 => {
            let result = input.u32()?;
            let made = antt_facade::Module::default();
            state.module_table.put(result, made)?;
        }
        // set_signature
        50 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a1 = state.signature_table.take(a1)?;
            antt_facade::Module::set_signature(state.module_table.get_mut(a0)?, a1);
        }
        // take_level
        51 => {
            let a0 = input.u32()?;
            antt_facade::Module::take_level(state.module_table.get_mut(a0)?);
        }
        // take_instance
        52 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.text()?;
            let a1 = state.path_table.take(a1)?;
            antt_facade::Module::take_instance(state.module_table.get_mut(a0)?, a1, a2);
        }
        // fingerprint
        53 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let made = antt_facade::Module::fingerprint(state.module_table.get(a0)?);
            state.fingerprint_table.put(result, made)?;
        }
        // open_module
        54 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a1 = state.path_table.take(a1)?;
            antt_facade::Module::open(state.module_table.get_mut(a0)?, a1);
        }
        // use_module
        55 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a1 = state.path_table.take(a1)?;
            antt_facade::Module::use_module(state.module_table.get_mut(a0)?, a1);
        }
        // pass_on
        56 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.text()?;
            let a1 = state.path_table.take(a1)?;
            antt_facade::Module::pass_on(state.module_table.get_mut(a0)?, a1, a2);
        }
        // unfold
        57 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.text()?;
            let a1 = state.path_table.take(a1)?;
            antt_facade::Module::unfold(state.module_table.get_mut(a0)?, a1, a2);
        }
        // withhold
        58 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.text()?;
            antt_facade::Module::withhold(state.module_table.get_mut(a0)?, a1, a2);
        }
        // import_line
        59 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.text()?;
            let a3 = input.text()?;
            let a4 = input.u32()?;
            antt_facade::Module::import_line(state.module_table.get_mut(a0)?, a1, a2, a3, a4);
        }
        // define
        60 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            let a2 = input.u32()?;
            let a3 = input.bool()?;
            let a4 = input.u32()?;
            antt_facade::Module::define_sent(state.module_table.get_mut(a0)?, a1, state.packer_table.get_mut(a2)?, a3, a4);
        }
        // parts_of
        61 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            let result = input.u32()?;
            let made = antt_facade::Parts::of(state.module_table.get(a0)?, a1);
            state.parts_table.put(result, made)?;
        }
        // begin_part
        62 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let made = antt_facade::Parts::begin(state.parts_table.get(a0)?);
            state.module_table.put(result, made)?;
        }
        // finish_part
        63 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            let a2 = input.u32()?;
            let a3 = input.u32()?;
            let a2 = state.module_table.take(a2)?;
            antt_facade::Parts::finish(state.parts_table.get(a0)?, a1, a2, a3);
        }
        // add_parts
        64 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.u32()?;
            let a0 = state.parts_table.take(a0)?;
            antt_facade::Parts::add_to(a0, state.module_table.get_mut(a1)?, a2);
        }
        // new_files
        65 => {
            let result = input.u32()?;
            let made = antt_facade::Files::default();
            state.files_table.put(result, made)?;
        }
        // add_file
        66 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            let a2 = input.text()?;
            let a3 = input.u32()?;
            antt_facade::Files::add(state.files_table.get_mut(a0)?, a1, a2, a3);
        }
        // new_project
        67 => {
            let result = input.u32()?;
            let made = antt_facade::Project::default();
            state.project_table.put(result, made)?;
        }
        // add_folder
        68 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            let a2 = input.text()?;
            antt_facade::Project::add_folder(state.project_table.get_mut(a0)?, a1, a2);
        }
        // hold_folder
        69 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            let a2 = input.text()?;
            let a3 = input.bytes()?;
            antt_facade::Project::hold_folder(state.project_table.get_mut(a0)?, a1, a2, a3);
        }
        // check_whole
        70 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Project::check_whole(state.project_table.get_mut(a0)?, a1);
        }
        // accept_axiom
        71 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Project::accept_axiom(state.project_table.get_mut(a0)?, a1);
        }
        // describe_axioms
        72 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            let a2 = input.usize()?;
            let result = input.u32()?;
            let made = antt_facade::Project::describe_axioms(state.project_table.get(a0)?, a1, a2);
            state.report_table.put(result, made)?;
        }
        // add_cache
        73 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            antt_facade::Project::add_cache(state.project_table.get_mut(a0)?, a1);
        }
        // number_greater_level_by
        74 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.text()?;
            let a1 = state.path_table.take(a1)?;
            antt_facade::Project::number_greater_level_by(state.project_table.get_mut(a0)?, a1, a2);
        }
        // type_by
        75 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.u32()?;
            let a3 = input.text()?;
            let a1 = state.path_table.take(a1)?;
            let a2 = state.path_table.take(a2)?;
            antt_facade::Project::type_by(state.project_table.get_mut(a0)?, a1, a2, a3);
        }
        // add_interface
        76 => {
            let a0 = input.u32()?;
            let a1 = input.bytes()?;
            antt_facade::Project::add_interface(state.project_table.get_mut(a0)?, a1);
        }
        // add_stored_interface
        77 => {
            let a0 = input.u32()?;
            let a1 = input.bytes()?;
            let a2 = input.text()?;
            let a3 = input.u64()?;
            let a4 = input.u64()?;
            let a5 = input.bytes()?;
            let a6 = input.bool()?;
            let a7 = input.bool()?;
            antt_facade::Project::add_stored_interface(state.project_table.get_mut(a0)?, a1, a2, a3, a4, a5, a6, a7);
        }
        // add_files
        78 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.u32()?;
            let a2 = state.files_table.take(a2)?;
            antt_facade::Project::add_files(state.project_table.get_mut(a0)?, state.path_table.get(a1)?, a2);
        }
        // redirect
        79 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.u32()?;
            let a1 = state.path_table.take(a1)?;
            let a2 = state.path_table.take(a2)?;
            antt_facade::Project::redirect(state.project_table.get_mut(a0)?, a1, a2);
        }
        // add_module
        80 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.u32()?;
            let a2 = state.module_table.take(a2)?;
            antt_facade::Project::add_module(state.project_table.get_mut(a0)?, state.path_table.get(a1)?, a2);
        }
        // export
        81 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            antt_facade::Project::export(state.project_table.get_mut(a0)?, state.path_table.get(a1)?);
        }
        // report_alone
        82 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            antt_facade::Project::report_alone(state.project_table.get_mut(a0)?, state.path_table.get(a1)?);
        }
        // mark_indirect
        83 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            antt_facade::Project::mark_indirect(state.project_table.get_mut(a0)?, state.path_table.get(a1)?);
        }
        // compute
        84 => {
            let a0 = input.u32()?;
            let a1 = input.u32()?;
            let a2 = input.text()?;
            antt_facade::Project::compute(state.project_table.get_mut(a0)?, state.path_table.get(a1)?, a2);
        }
        // check
        85 => {
            let a0 = input.u32()?;
            let a1 = input.text()?;
            let a2 = input.usize()?;
            let result = input.u32()?;
            let a0 = state.project_table.take(a0)?;
            let made = antt_facade::check(a0, a1, a2);
            state.report_table.put(result, made)?;
        }
        // fingerprint_word
        86 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.u64(antt_facade::Fingerprint::word(state.fingerprint_table.get(a0)?, a1));
        }
        // public_functions
        87 => {
            let a0 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::public_functions(a0);
            state.names_table.put(result, made)?;
        }
        // given_fields
        88 => {
            let a0 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::given_fields(a0);
            state.names_table.put(result, made)?;
        }
        // public_modules
        89 => {
            let a0 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::public_modules(a0);
            state.names_table.put(result, made)?;
        }
        // named_paths
        90 => {
            let a0 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::named_paths(a0);
            state.names_table.put(result, made)?;
        }
        // name_count
        91 => {
            let a0 = input.u32()?;
            reply.usize(antt_facade::Names::count(state.names_table.get(a0)?));
        }
        // name_at
        92 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.bytes(antt_facade::Names::get(state.names_table.get(a0)?, a1).as_bytes());
        }
        // product
        93 => {
            let a0 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::Product::new(a0);
            state.product_table.put(result, made)?;
        }
        // product_variable
        94 => {
            let a0 = input.u32()?;
            reply.bytes(antt_facade::Product::variable(state.product_table.get(a0)?).as_bytes());
        }
        // factor_count
        95 => {
            let a0 = input.u32()?;
            reply.usize(antt_facade::Product::count(state.product_table.get(a0)?));
        }
        // factor_head
        96 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.bytes(antt_facade::Product::head(state.product_table.get(a0)?, a1).as_bytes());
        }
        // factor_start
        97 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.usize(antt_facade::Product::start(state.product_table.get(a0)?, a1));
        }
        // factor_end
        98 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.usize(antt_facade::Product::end(state.product_table.get(a0)?, a1));
        }
        // binds_elsewhere
        99 => {
            let a0 = input.text()?;
            let a1 = input.text()?;
            let a2 = input.usize()?;
            reply.bool(antt_facade::binds_elsewhere(a0, a1, a2));
        }
        // binders
        100 => {
            let a0 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::binders(a0);
            state.names_table.put(result, made)?;
        }
        // arguments
        101 => {
            let a0 = input.text()?;
            let a1 = input.text()?;
            let a2 = input.usize()?;
            let result = input.u32()?;
            let made = antt_facade::arguments(a0, a1, a2);
            state.names_table.put(result, made)?;
        }
        // names_in_import
        102 => {
            let a0 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::names_in_import(a0);
            state.names_table.put(result, made)?;
        }
        // whole_paths
        103 => {
            let a0 = input.text()?;
            let a1 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::whole_paths(a0, a1);
            state.names_table.put(result, made)?;
        }
        // parsed
        104 => {
            let a0 = input.text()?;
            let result = input.u32()?;
            let made = antt_facade::Parsed::new(a0);
            state.parsed_table.put(result, made)?;
        }
        // part_count
        105 => {
            let a0 = input.u32()?;
            reply.usize(antt_facade::Parsed::count(state.parsed_table.get(a0)?));
        }
        // part_kind
        106 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.u32(antt_facade::Parsed::kind(state.parsed_table.get(a0)?, a1));
        }
        // part_name
        107 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.bytes(antt_facade::Parsed::name(state.parsed_table.get(a0)?, a1).as_bytes());
        }
        // first_child
        108 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.u32(antt_facade::Parsed::first(state.parsed_table.get(a0)?, a1));
        }
        // child_count
        109 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.u32(antt_facade::Parsed::child_count(state.parsed_table.get(a0)?, a1));
        }
        // has_hash
        110 => {
            let a0 = input.bytes()?;
            let a1 = input.text()?;
            reply.bool(antt_facade::has_hash(a0, a1));
        }
        // records_length
        111 => {
            let a0 = input.bytes()?;
            reply.usize(antt_facade::records_length(a0));
        }
        // is_accepted
        112 => {
            let a0 = input.u32()?;
            reply.bool(antt_facade::Report::is_accepted(state.report_table.get(a0)?));
        }
        // interface
        113 => {
            let a0 = input.u32()?;
            reply.bytes(antt_facade::Report::interface(state.report_table.get(a0)?));
        }
        // described_axioms
        114 => {
            let a0 = input.u32()?;
            let result = input.u32()?;
            let made = antt_facade::Report::axioms(state.report_table.get(a0)?);
            state.names_table.put(result, made)?;
        }
        // computed_count
        115 => {
            let a0 = input.u32()?;
            reply.usize(antt_facade::Report::computed_count(state.report_table.get(a0)?));
        }
        // computed_at
        116 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            reply.bytes(antt_facade::Report::computed(state.report_table.get(a0)?, a1));
        }
        // error_count
        117 => {
            let a0 = input.u32()?;
            reply.usize(antt_facade::Report::error_count(state.report_table.get(a0)?));
        }
        // error_at
        118 => {
            let a0 = input.u32()?;
            let a1 = input.usize()?;
            let result = input.u32()?;
            let made = antt_facade::Report::error(state.report_table.get(a0)?, a1);
            state.error_table.put(result, made)?;
        }
        // location_id
        119 => {
            let a0 = input.u32()?;
            reply.u32(antt_facade::Error::location_id(state.error_table.get(a0)?));
        }
        // has_range
        120 => {
            let a0 = input.u32()?;
            reply.bool(antt_facade::Error::has_range(state.error_table.get(a0)?));
        }
        // start
        121 => {
            let a0 = input.u32()?;
            reply.u32(antt_facade::Error::start(state.error_table.get(a0)?));
        }
        // end
        122 => {
            let a0 = input.u32()?;
            reply.u32(antt_facade::Error::end(state.error_table.get(a0)?));
        }
        // is_undefined
        123 => {
            let a0 = input.u32()?;
            reply.bool(antt_facade::Error::is_undefined(state.error_table.get(a0)?));
        }
        // message
        124 => {
            let a0 = input.u32()?;
            reply.bytes(antt_facade::Error::message(state.error_table.get(a0)?).as_bytes());
        }
        // drop_path
        125 => {
            let a0 = input.u32()?;
            drop(state.path_table.take(a0)?);
        }
        // drop_term
        126 => {
            let a0 = input.u32()?;
            drop(state.term_table.take(a0)?);
        }
        // drop_level
        127 => {
            let a0 = input.u32()?;
            drop(state.level_table.take(a0)?);
        }
        // drop_levels
        128 => {
            let a0 = input.u32()?;
            drop(state.levels_table.take(a0)?);
        }
        // drop_signature
        129 => {
            let a0 = input.u32()?;
            drop(state.signature_table.take(a0)?);
        }
        // drop_packer
        130 => {
            let a0 = input.u32()?;
            drop(state.packer_table.take(a0)?);
        }
        // drop_module
        131 => {
            let a0 = input.u32()?;
            drop(state.module_table.take(a0)?);
        }
        // drop_parts
        132 => {
            let a0 = input.u32()?;
            drop(state.parts_table.take(a0)?);
        }
        // drop_files
        133 => {
            let a0 = input.u32()?;
            drop(state.files_table.take(a0)?);
        }
        // drop_project
        134 => {
            let a0 = input.u32()?;
            drop(state.project_table.take(a0)?);
        }
        // drop_fingerprint
        135 => {
            let a0 = input.u32()?;
            drop(state.fingerprint_table.take(a0)?);
        }
        // drop_names
        136 => {
            let a0 = input.u32()?;
            drop(state.names_table.take(a0)?);
        }
        // drop_product
        137 => {
            let a0 = input.u32()?;
            drop(state.product_table.take(a0)?);
        }
        // drop_parsed
        138 => {
            let a0 = input.u32()?;
            drop(state.parsed_table.take(a0)?);
        }
        // drop_report
        139 => {
            let a0 = input.u32()?;
            drop(state.report_table.take(a0)?);
        }
        // drop_error
        140 => {
            let a0 = input.u32()?;
            drop(state.error_table.take(a0)?);
        }
        _ => return Err(Malformed),
    }
    Ok(())
}
