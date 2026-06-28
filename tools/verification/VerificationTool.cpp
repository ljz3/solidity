/*
	This file is part of solidity.

	solidity is free software: you can redistribute it and/or modify
	it under the terms of the GNU General Public License as published by
	the Free Software Foundation, either version 3 of the License, or
	(at your option) any later version.

	solidity is distributed in the hope that it will be useful,
	but WITHOUT ANY WARRANTY; without even the implied warranty of
	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
	GNU General Public License for more details.

	You should have received a copy of the GNU General Public License
	along with solidity.  If not, see <http://www.gnu.org/licenses/>.
*/
// SPDX-License-Identifier: GPL-3.0

#include <tools/verification/VerificationTool.h>

#include <libsolidity/interface/ReadFile.h>
#include <libsolidity/interface/SMTSolverCommand.h>
#include <libsolidity/interface/StandardCompiler.h>
#include <libsolutil/CommonData.h>
#include <libsolutil/FunctionSelector.h>
#include <libsolutil/JSON.h>
#include <libsolutil/picosha2.h>

#include <test/evmc/evmc.h>
#include <test/evmc/loader.h>

#include <boost/algorithm/string.hpp>
#include <boost/filesystem.hpp>
#include <boost/range/iterator_range.hpp>

#include <algorithm>
#include <chrono>
#include <cstring>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <optional>
#include <regex>
#include <sstream>
#include <stdexcept>

using namespace std::string_literals;
namespace fs = boost::filesystem;

namespace solidity::tools::verification
{

namespace
{

static std::set<std::string> const c_allowedPrefixes{
	"ABI",
	"CALL",
	"COMP",
	"CONTRACT",
	"GLOBAL",
	"LAYOUT",
	"SRC",
	"TYPE",
	"YUL"
};

static std::vector<std::string> const c_requiredFields{
	"Formal statement",
	"Interpretation",
	"Preconditions/scope",
	"Citations"
};

static std::set<std::string> const c_knownTruePositiveInvariants{
	"INV-TYPE-009"
};

struct PendingInvariant
{
	Invariant invariant;
	std::map<std::string, std::string> fields;
	std::optional<std::string> currentField;
};

struct Rule
{
	std::string prefix;
	std::vector<std::pair<int, int>> ranges;
	std::string className;
	std::string symbolicBuilder;
	std::string symbolicStrategy;
	uint32_t symbolicTimeoutSeconds;
	std::string fuzzFallback;
	uint32_t defaultPriority;
};

std::vector<Rule> const& rules()
{
	static std::vector<Rule> const ruleSet{
		{"INV-ABI", {{1, 3}, {5, 12}, {20, 20}, {22, 22}}, "ABI encoding algebra", "AlgebraicSMTObligation", "SMT byte-vector/integer obligations over selectors, lengths, offsets, padding, and helper equivalences", 30, "invariant_abi_fuzzer", 80},
		{"INV-ABI", {{4, 4}, {13, 13}}, "ABI type projection", "FrontendStaticObligation", "Frontend ABI canonical type projection and dynamic/static classification", 10, "invariant_sol_frontend_fuzzer", 70},
		{"INV-ABI", {{14, 16}, {23, 23}}, "Event/error wire format", "CompilerOutputObligation", "Compiler-output and SMT obligations over topics, selectors, indexed hashing, and custom error payloads", 10, "invariant_abi_fuzzer", 75},
		{"INV-ABI", {{17, 19}}, "ABI JSON schema", "CompilerOutputObligation", "Compiler ABI JSON field, tuple component, and special-function schema checks", 10, "invariant_sol_frontend_fuzzer", 60},
		{"INV-ABI", {{21, 21}}, "Packed encoding", "AlgebraicSMTObligation", "Bounded SMT obligations for in-place and array element packing", 30, "invariant_abi_fuzzer", 70},

		{"INV-COMP", {{1, 7}}, "Metadata and CBOR", "CompilerOutputObligation", "Compiler metadata JSON, canonical formatting, bytecode suffix, and CBOR trailer checks", 10, "invariant_metadata_layout_fuzzer", 70},
		{"INV-COMP", {{8, 8}, {10, 11}, {13, 13}}, "Yul optimizer structural contracts", "YulOptimizerObligation", "Yul AST pass obligations for uniqueness, normal form, removal scope, and retained side effects", 10, "invariant_yul_fuzzer", 65},
		{"INV-COMP", {{9, 9}, {12, 12}}, "Yul optimizer semantic/store contracts", "YulOptimizerObligation", "Yul optimizer SMT-equivalence or store-state obligation after documented prerequisites", 60, "invariant_yul_fuzzer", 85},

		{"INV-CONTRACT", {{1, 4}}, "Visibility and getters", "FrontendStaticObligation", "Frontend symbol visibility, generated getter signatures, and internal/external lookup checks", 10, "invariant_sol_frontend_fuzzer", 60},
		{"INV-CONTRACT", {{5, 6}}, "Mutability restrictions", "FrontendStaticObligation", "Frontend mutability restrictions plus IR/staticcall obligation metadata", 10, "invariant_sol_runtime_fuzzer", 70},
		{"INV-CONTRACT", {{7, 8}}, "Receive/fallback shape and dispatch", "FrontendStaticObligation", "Special-function declaration shape and dispatch obligation metadata", 10, "invariant_sol_runtime_fuzzer", 70},
		{"INV-CONTRACT", {{9, 10}}, "Overload rules", "FrontendStaticObligation", "ABI collision and unique overload resolution checks", 10, "invariant_sol_frontend_fuzzer", 60},
		{"INV-CONTRACT", {{11, 12}}, "Custom errors", "FrontendStaticObligation", "Custom error declaration, inheritance, construction, and external catch boundary checks", 10, "invariant_sol_runtime_fuzzer", 65},
		{"INV-CONTRACT", {{13, 15}}, "Constants and immutables", "CompilerOutputObligation", "Storage exclusion, immutable patching, and constant-expression compiler-output checks", 10, "invariant_metadata_layout_fuzzer", 65},
		{"INV-CONTRACT", {{16, 17}}, "Interfaces", "FrontendStaticObligation", "Interface restrictions and virtuality checks", 10, "invariant_sol_frontend_fuzzer", 55},
		{"INV-CONTRACT", {{18, 21}, {43, 43}}, "Libraries", "CompilerOutputObligation", "Library call, selector convention, restriction, and copy-boundary compiler/runtime checks", 10, "invariant_sol_runtime_fuzzer", 75},
		{"INV-CONTRACT", {{22, 28}, {31, 33}}, "Inheritance and overriding", "FrontendStaticObligation", "C3 linearization, override eligibility, specifier, shadowing, and dynamic dispatch checks", 10, "invariant_sol_frontend_fuzzer", 65},
		{"INV-CONTRACT", {{29, 30}, {34, 35}}, "Constructors and abstract contracts", "FrontendStaticObligation", "Constructor graph, runtime-code exclusion, argument completeness, uniqueness, and abstract-instantiation checks", 10, "invariant_sol_runtime_fuzzer", 65},
		{"INV-CONTRACT", {{36, 39}}, "Modifiers", "FrontendStaticObligation", "Modifier inheritance, placeholder insertion, evaluation order, and return-flow obligation metadata", 10, "invariant_sol_runtime_fuzzer", 70},
		{"INV-CONTRACT", {{40, 42}}, "using for", "FrontendStaticObligation", "Attachment, function-list/operator, lexical-scope, and global-extension checks", 10, "invariant_sol_frontend_fuzzer", 55},

		{"INV-CALL", {{1, 3}}, "Internal/external calls", "ExecutionSMTObligation", "Execution obligation metadata for jump vs message call behavior and memory copying", 60, "invariant_sol_runtime_fuzzer", 80},
		{"INV-CALL", {{4, 5}}, "Named calls and creation availability", "FrontendStaticObligation", "Named parameter matching and known creation target checks", 10, "invariant_sol_frontend_fuzzer", 55},
		{"INV-CALL", {{6, 7}}, "Contract creation semantics", "ExecutionSMTObligation", "Execution SMT obligation metadata for creation failure, value, salt, and constructor inputs", 60, "invariant_sol_runtime_fuzzer", 75},
		{"INV-CALL", {{8, 8}, {10, 11}, {15, 15}, {17, 18}}, "Evaluation, scoping, unchecked, require, try target", "ExecutionSMTObligation", "Frontend plus execution obligation metadata for order, lexical unchecked scope, eager require, and try targets", 60, "invariant_sol_runtime_fuzzer", 70},
		{"INV-CALL", {{9, 9}}, "Default values", "AlgebraicSMTObligation", "SMT obligation over default(T) and compiler initialization checks", 30, "invariant_sol_runtime_fuzzer", 60},
		{"INV-CALL", {{12, 14}, {16, 16}, {19, 20}}, "Exceptions and error dispatch", "ExecutionSMTObligation", "Execution obligation metadata for revert atomicity, bubbling, panic codes, catch dispatch, and state effects", 60, "invariant_sol_runtime_fuzzer", 80},

		{"INV-GLOBAL", {{1, 2}}, "Unit suffixes", "AlgebraicSMTObligation", "Algebraic literal multiplier obligations", 30, "invariant_sol_frontend_fuzzer", 50},
		{"INV-GLOBAL", {{5, 5}}, "addmod and mulmod", "AlgebraicSMTObligation", "Integer obligation over arbitrary-precision intermediate arithmetic and non-zero modulus", 30, "invariant_sol_runtime_fuzzer", 65},
		{"INV-GLOBAL", {{6, 7}}, "Hash and signature built-ins", "FrontendStaticObligation", "Static type and structural crypto builtin obligations", 10, "invariant_sol_runtime_fuzzer", 60},
		{"INV-GLOBAL", {{8, 8}}, "erc7201 formula", "AlgebraicSMTObligation", "Algebraic mask and offset shape obligation with concrete Keccak delegated to runtime checks", 30, "invariant_sol_runtime_fuzzer", 60},
		{"INV-GLOBAL", {{9, 11}}, "type(...) introspection", "CompilerOutputObligation", "Compiler output and frontend obligations for names, code values, interface ID, and integer bounds", 10, "invariant_sol_runtime_fuzzer", 60},

		{"INV-SRC", {{1, 4}}, "SPDX and pragmas", "FrontendStaticObligation", "Metadata inclusion, file-local pragma, version, and ABI coder scope checks", 10, "invariant_sol_frontend_fuzzer", 55},
		{"INV-SRC", {{5, 7}}, "Import symbol semantics", "FrontendStaticObligation", "Global namespace import-all, namespace import, and selective aliasing checks", 10, "invariant_import_fuzzer", 65},
		{"INV-SRC", {{8, 13}}, "VFS and import resolution", "AlgebraicSMTObligation", "VFS identity, callback failure, Standard JSON key, direct/relative classification, and relative algorithm checks", 30, "invariant_import_fuzzer", 75},
		{"INV-SRC", {{14, 17}}, "CLI/HFL paths", "AlgebraicSMTObligation", "Base/include order, CLI normalization/stripping, and allowed path checks", 30, "invariant_import_fuzzer", 70},
		{"INV-SRC", {{18, 20}}, "Remappings", "AlgebraicSMTObligation", "Remapping match, domain limitation, and priority checks", 30, "invariant_import_fuzzer", 70},
		{"INV-SRC", {{21, 21}}, "URL imports", "AlgebraicSMTObligation", "URL prefix treatment and file:// stripping checks", 30, "invariant_import_fuzzer", 55},

		{"INV-LAYOUT", {{1, 6}}, "Static, transient, and custom storage layout", "CompilerOutputObligation", "Compiler-output plus SMT layout arithmetic for storage spaces, packing, inheritance order, and layout-at base", 10, "invariant_metadata_layout_fuzzer", 70},
		{"INV-LAYOUT", {{7, 11}}, "Dynamic storage, mappings, bytes, strings", "AlgebraicSMTObligation", "Slot formula, key encoding, nested array, and short/long bytes/string obligations", 30, "invariant_metadata_layout_fuzzer", 70},
		{"INV-LAYOUT", {{12, 13}}, "Layout stability and JSON shape", "CompilerOutputObligation", "Storage layout JSON shape and storage interface classification checks", 10, "invariant_metadata_layout_fuzzer", 55},
		{"INV-LAYOUT", {{14, 18}}, "Memory and calldata layout", "ExecutionSMTObligation", "Execution obligations for reserved regions, monotonic allocation, arrays, calldata ABI layout, and constructor args", 60, "invariant_sol_runtime_fuzzer", 75},
		{"INV-LAYOUT", {{19, 22}}, "Transient storage runtime", "ExecutionSMTObligation", "Execution obligations for transient storage lifetime, ownership, mutability, and revert behavior", 60, "invariant_sol_runtime_fuzzer", 75},

		{"INV-TYPE", {{1, 7}}, "Primitive value types and integer operators", "AlgebraicSMTObligation", "Range, checked arithmetic, shift, division, modulo, exponentiation, and panic obligations", 30, "invariant_sol_runtime_fuzzer", 80},
		{"INV-TYPE", {{8, 9}}, "Address and contract types", "FrontendStaticObligation", "Conversion, inheritance convertibility, ABI/address representation, and member checks", 10, "invariant_sol_frontend_fuzzer", 60},
		{"INV-TYPE", {{10, 10}, {22, 27}}, "Fixed bytes, arrays, bytes/string, memory arrays, slices", "ExecutionSMTObligation", "Frontend plus execution obligations for indexing, lengths, bounds, allocation, and slices", 60, "invariant_sol_runtime_fuzzer", 75},
		{"INV-TYPE", {{11, 15}}, "Literals", "FrontendStaticObligation", "Literal parsing, precision, underscores, string/unicode/hex domains, and conversion checks", 10, "invariant_sol_frontend_fuzzer", 55},
		{"INV-TYPE", {{16, 19}}, "Enums, UDVTs, and function types", "FrontendStaticObligation", "Enum, UDVT, and function-type frontend checks plus execution obligation metadata for panics", 10, "invariant_sol_runtime_fuzzer", 70},
		{"INV-TYPE", {{20, 21}}, "Reference data locations and alias/copy", "ExecutionSMTObligation", "Copy-vs-alias execution obligations for storage, memory, and calldata", 60, "invariant_sol_runtime_fuzzer", 75},
		{"INV-TYPE", {{28, 30}}, "Mappings", "FrontendStaticObligation", "Mapping key restriction, default, non-enumerability, and storage-only location checks", 10, "invariant_sol_runtime_fuzzer", 65},
		{"INV-TYPE", {{31, 33}}, "Operators, ternary, delete", "ExecutionSMTObligation", "Common-type, selective ternary evaluation, and delete-effect obligations", 60, "invariant_sol_runtime_fuzzer", 70},
		{"INV-TYPE", {{34, 34}}, "Fixed point limitation", "FrontendStaticObligation", "Fixed/ufixed declaration and assignment rejection checks", 10, "invariant_sol_frontend_fuzzer", 45},

		{"INV-YUL", {{1, 4}}, "Yul syntax and literals", "FrontendStaticObligation", "Yul parser and SMT literal word obligation metadata", 10, "invariant_yul_fuzzer", 55},
		{"INV-YUL", {{5, 6}}, "Yul declarations and assignment", "FrontendStaticObligation", "Yul initialization, arity, type matching, and distinct LHS checks", 10, "invariant_yul_fuzzer", 55},
		{"INV-YUL", {{7, 9}}, "Yul control flow", "FrontendStaticObligation", "Yul static and formal control-mode checks", 10, "invariant_yul_fuzzer", 60},
		{"INV-YUL", {{10, 13}}, "Yul scoping, closures, value counts, type conversion", "FrontendStaticObligation", "Yul visibility, closure, shadowing, value count, and exact type matching checks", 10, "invariant_yul_fuzzer", 60},
		{"INV-YUL", {{14, 17}}, "Yul formal evaluation", "AlgebraicSMTObligation", "Algebraic obligations over formal block, statement, function-call, and conditional evaluation rules", 30, "invariant_yul_fuzzer", 70}
	};
	return ruleSet;
}

std::string trimCopy(std::string _value)
{
	boost::algorithm::trim(_value);
	return _value;
}

std::vector<std::string> splitLines(std::string const& _contents)
{
	std::vector<std::string> lines;
	std::stringstream input(_contents);
	std::string line;
	while (std::getline(input, line))
	{
		if (!line.empty() && line.back() == '\r')
			line.pop_back();
		lines.emplace_back(std::move(line));
	}
	return lines;
}

std::string idPrefix(std::string const& _id)
{
	auto firstDash = _id.find('-');
	auto secondDash = _id.find('-', firstDash == std::string::npos ? firstDash : firstDash + 1);
	if (firstDash == std::string::npos || secondDash == std::string::npos)
		throw std::runtime_error("Malformed invariant ID: " + _id);
	return _id.substr(firstDash + 1, secondDash - firstDash - 1);
}

int idNumber(std::string const& _id)
{
	auto lastDash = _id.rfind('-');
	if (lastDash == std::string::npos)
		throw std::runtime_error("Malformed invariant ID: " + _id);
	return std::stoi(_id.substr(lastDash + 1));
}

bool ruleMatches(Rule const& _rule, std::string const& _id)
{
	if (!boost::algorithm::starts_with(_id, _rule.prefix + "-"))
		return false;
	int const number = idNumber(_id);
	return std::any_of(_rule.ranges.begin(), _rule.ranges.end(), [number](auto const& _range) {
		return _range.first <= number && number <= _range.second;
	});
}

void appendField(PendingInvariant& _pending, std::string const& _line)
{
	if (!_pending.currentField)
		return;
	auto& value = _pending.fields[*_pending.currentField];
	if (!value.empty())
		value += "\n";
	value += trimCopy(_line);
}

std::optional<Invariant> finishPending(PendingInvariant& _pending)
{
	if (_pending.invariant.id.empty())
		return std::nullopt;

	for (auto const& field: c_requiredFields)
	{
		if (!_pending.fields.count(field) || trimCopy(_pending.fields[field]).empty())
			throw std::runtime_error("Missing required field '" + field + "' for invariant " + _pending.invariant.id);
	}

	_pending.invariant.formalStatement = trimCopy(_pending.fields["Formal statement"]);
	_pending.invariant.interpretation = trimCopy(_pending.fields["Interpretation"]);
	_pending.invariant.preconditionsScope = trimCopy(_pending.fields["Preconditions/scope"]);
	_pending.invariant.citations = trimCopy(_pending.fields["Citations"]);
	return _pending.invariant;
}

Json registryToJson(std::vector<Invariant> const& _registry)
{
	Json result = Json::array();
	for (auto const& invariant: _registry)
		result.push_back(toJson(invariant));
	return result;
}

std::string makeRunId(std::string const& _registryHash)
{
	auto const now = std::chrono::system_clock::now().time_since_epoch();
	auto const micros = std::chrono::duration_cast<std::chrono::microseconds>(now).count();
	return "run-" + _registryHash.substr(0, 12) + "-" + std::to_string(micros);
}

Json statusEnvelope(std::string const& _runId, std::string const& _registryHash, std::string const& _version)
{
	Json result;
	result["run_id"] = _runId;
	result["registry_hash"] = _registryHash;
	result["solidity_version"] = _version;
	result["backend_version"] = "verification-tool/1";
	return result;
}

bool containsText(Invariant const& _invariant, std::string _needle)
{
	if (_needle.empty())
		return true;
	boost::algorithm::to_lower(_needle);
	std::string haystack =
		_invariant.id + "\n" +
		_invariant.title + "\n" +
		_invariant.formalStatement + "\n" +
		_invariant.interpretation + "\n" +
		_invariant.preconditionsScope + "\n" +
		_invariant.citations;
	boost::algorithm::to_lower(haystack);
	return haystack.find(_needle) != std::string::npos;
}

void increment(Json& _object, std::string const& _key)
{
	_object[_key] = _object.value(_key, 0) + 1;
}

bool containsCaseInsensitive(std::string _haystack, std::string _needle)
{
	boost::algorithm::to_lower(_haystack);
	boost::algorithm::to_lower(_needle);
	return _haystack.find(_needle) != std::string::npos;
}

std::string generatorFamilyFor(Strategy const& _strategy)
{
	if (containsCaseInsensitive(_strategy.fuzzFallback, "abi"))
		return "abi_generator";
	if (containsCaseInsensitive(_strategy.fuzzFallback, "import"))
		return "source_import_generator";
	if (containsCaseInsensitive(_strategy.fuzzFallback, "yul"))
		return "yul_generator";
	if (containsCaseInsensitive(_strategy.fuzzFallback, "metadata") || containsCaseInsensitive(_strategy.className, "layout"))
		return "metadata_layout_generator";
	if (containsCaseInsensitive(_strategy.fuzzFallback, "runtime") || _strategy.symbolicBuilder == "ExecutionSMTObligation")
		return "runtime_contract_generator";
	return "static_contract_generator";
}

std::string oracleFamilyFor(Strategy const& _strategy)
{
	if (_strategy.id == "INV-GLOBAL-009")
		return "contract_type_code_oracle";
	if (containsCaseInsensitive(_strategy.className, "ABI") || containsCaseInsensitive(_strategy.fuzzFallback, "abi"))
		return "abi_formula_oracle";
	if (containsCaseInsensitive(_strategy.className, "Metadata") || containsCaseInsensitive(_strategy.className, "CBOR"))
		return "metadata_cbor_oracle";
	if (containsCaseInsensitive(_strategy.className, "Yul") || containsCaseInsensitive(_strategy.fuzzFallback, "yul"))
		return "yul_static_oracle";
	if (containsCaseInsensitive(_strategy.className, "Import") || containsCaseInsensitive(_strategy.className, "SPDX") || containsCaseInsensitive(_strategy.fuzzFallback, "import"))
		return "source_resolution_oracle";
	if (containsCaseInsensitive(_strategy.className, "Layout") || containsCaseInsensitive(_strategy.fuzzFallback, "layout"))
		return "layout_formula_oracle";
	if (containsCaseInsensitive(_strategy.className, "type") || containsCaseInsensitive(_strategy.className, "value") || containsCaseInsensitive(_strategy.className, "operator"))
		return "type_value_oracle";
	if (_strategy.symbolicBuilder == "ExecutionSMTObligation" || containsCaseInsensitive(_strategy.fuzzFallback, "runtime"))
		return "runtime_trace_oracle";
	return "frontend_static_oracle";
}

bool requiresRuntimeVM(Strategy const& _strategy)
{
	return _strategy.symbolicBuilder == "ExecutionSMTObligation";
}

uint64_t hashToUint64(std::string const& _value)
{
	std::string const hash = picosha2::hash256_hex_string(_value);
	return std::stoull(hash.substr(0, 16), nullptr, 16);
}

std::string caseId(
	std::string const& _registryHash,
	std::string const& _id,
	TestSettings const& _settings,
	uint64_t _iteration,
	uint64_t _userSeed
)
{
	Json value;
	value["registry_hash"] = _registryHash;
	value["id"] = _id;
	value["settings"] = toJson(_settings);
	value["iteration"] = _iteration;
	value["user_seed"] = _userSeed;
	return picosha2::hash256_hex_string(util::jsonCompactPrint(value)).substr(0, 24);
}

uint64_t generatedSeed(
	std::string const& _registryHash,
	std::string const& _id,
	TestSettings const& _settings,
	uint64_t _iteration,
	uint64_t _userSeed
)
{
	return hashToUint64(_registryHash + ":" + _id + ":" + util::jsonCompactPrint(toJson(_settings)) + ":" + std::to_string(_iteration) + ":" + std::to_string(_userSeed));
}

int invariantOrdinal(std::string const& _id)
{
	return idNumber(_id);
}

std::string invariantPrefix(std::string const& _id)
{
	return idPrefix(_id);
}

std::string runtimeVMPath(InvariantTestOptions const& _options)
{
	if (_options.vmPath && !_options.vmPath->empty())
		return *_options.vmPath;
	if (char const* vm = std::getenv("ETH_EVMONE"))
		if (std::string(vm).size() > 0)
			return vm;
	return {};
}

Json frontendExpected(std::string const& _id, Json const&)
{
	Json expected;
	expected["backend"] = "standard-json";
	expected["compilation_success"] = true;
	expected["main_source_present"] = true;
	expected["contract_name"] = "C";
	expected["public_function_f"] = true;
	expected["diagnostic_errors"] = 0;
	expected["id_prefix"] = invariantPrefix(_id);
	return expected;
}

Json abiExpected(std::string const& _id, Json const&)
{
	Json expected;
	expected["backend"] = "standard-json";
	expected["compilation_success"] = true;
	expected["function_count"] = 6;
	expected["event_count"] = 1;
	expected["error_count"] = 1;
	expected["function_f_inputs"] = 2;
	expected["event_indexed_inputs"] = 1;
	expected["error_inputs"] = 1;
	expected["word_size"] = 32;
	expected["id_prefix"] = invariantPrefix(_id);
	return expected;
}

Json metadataExpected(std::string const& _id, TestSettings const& _settings, Json const&)
{
	Json expected;
	expected["backend"] = "standard-json";
	expected["compilation_success"] = true;
	expected["has_metadata_json"] = true;
	expected["metadata_hash_mode"] = _settings.metadataHash;
	expected["has_cbor_trailer"] = _settings.appendCBOR;
	expected["literal_content"] = _settings.useLiteralContent;
	expected["optimizer_runs_bounded"] = !_settings.optimizerEnabled || _settings.optimizerRuns <= 1000000;
	expected["id_prefix"] = invariantPrefix(_id);
	return expected;
}

Json sourceExpected(std::string const& _id, Json const& _input)
{
	std::vector<std::string> parts = _input["path_parts"].get<std::vector<std::string>>();
	Json expected;
	expected["backend"] = "standard-json";
	expected["compilation_success"] = true;
	expected["source_unit"] = boost::algorithm::join(parts, "/");
	expected["source_count"] = 2;
	expected["main_source_present"] = true;
	expected["imported_source_present"] = true;
	expected["imported_contract_present"] = true;
	expected["id_prefix"] = invariantPrefix(_id);
	return expected;
}

Json layoutExpected(std::string const& _id, Json const&)
{
	Json expected;
	expected["backend"] = "standard-json";
	expected["compilation_success"] = true;
	expected["a_slot"] = "0";
	expected["a_offset"] = 0;
	expected["b_slot"] = "0";
	expected["b_offset"] = 16;
	expected["c_slot"] = "1";
	expected["c_offset"] = 0;
	expected["d_slot"] = "2";
	expected["d_offset"] = 0;
	expected["id_prefix"] = invariantPrefix(_id);
	return expected;
}

Json typeValueExpected(std::string const& _id, Json const& _input)
{
	uint64_t const width = _input["bit_width"].get<uint64_t>();
	Json expected;
	expected["backend"] = "standard-json";
	expected["bit_width"] = width;
	expected["compilation_success"] = true;
	expected["id_prefix"] = invariantPrefix(_id);
	return expected;
}

Json contractTypeCodeExpected(std::string const& _id, Json const&)
{
	Json expected;
	expected["backend"] = "standard-json";
	expected["allowed_derived_base_creation"] = true;
	expected["allowed_derived_base_runtime"] = true;
	expected["rejected_direct_self_creation"] = true;
	expected["rejected_reachable_inherited_cycle"] = true;
	expected["circular_error_code"] = "7813";
	expected["id_prefix"] = invariantPrefix(_id);
	return expected;
}

Json runtimeExpected(std::string const& _id, Json const&, InvariantTestOptions const& _options)
{
	Json expected;
	expected["backend"] = "evmc-vm";
	expected["vm_configured"] = !runtimeVMPath(_options).empty();
	expected["executed"] = true;
	expected["status_code"] = "success";
	expected["return_value"] = 10;
	expected["return_data_bytes"] = 32;
	expected["logs"] = 0;
	expected["storage_writes"] = 0;
	expected["id_prefix"] = invariantPrefix(_id);
	return expected;
}

Json yulExpected(std::string const&, Json const&)
{
	Json expected;
	expected["backend"] = "standard-json-yul";
	expected["compilation_success"] = true;
	expected["bytecode_nonempty"] = true;
	expected["ast_available"] = true;
	expected["ir_available"] = true;
	return expected;
}

std::string caseMainSourceName(GeneratedCase const& _case)
{
	return _case.input.value("source_unit", "src/Case.sol");
}

std::string importedSourceName()
{
	return "src/Imported.sol";
}

std::string abiCoderPragma(TestSettings const& _settings)
{
	return _settings.abiCoder == "v1" ? "pragma abicoder v1;\n" : "pragma abicoder v2;\n";
}

std::string solidityCaseSource(GeneratedCase const& _case)
{
	return
		"// SPDX-License-Identifier: GPL-3.0\n"
		"pragma solidity >=0.8.0;\n" +
		abiCoderPragma(_case.settings) +
		"import \"./Imported.sol\";\n"
		"contract C is Imported {\n"
		"    uint128 public a;\n"
		"    uint128 public b;\n"
		"    uint256 public c;\n"
		"    uint8 public d;\n"
		"    event CaseEvent(uint256 indexed topic, bytes data);\n"
		"    error CaseError(uint256 code);\n"
		"    function f(uint256 x, bytes memory data) public pure returns (uint256) {\n"
		"        return x + data.length;\n"
		"    }\n"
		"}\n";
}

std::string importedSource()
{
	return
		"// SPDX-License-Identifier: GPL-3.0\n"
		"pragma solidity >=0.8.0;\n"
		"contract Imported {\n"
		"    function importedValue() public pure returns (uint256) { return 42; }\n"
		"}\n";
}

Json standardSolidityInput(GeneratedCase const& _case, std::string const& _source)
{
	Json input;
	input["language"] = "Solidity";
	input["sources"][caseMainSourceName(_case)]["content"] = _source;
	input["sources"][importedSourceName()]["content"] = importedSource();
	input["settings"]["optimizer"]["enabled"] = _case.settings.optimizerEnabled;
	input["settings"]["optimizer"]["runs"] = _case.settings.optimizerRuns;
	input["settings"]["viaIR"] = _case.settings.viaIR;
	input["settings"]["metadata"]["bytecodeHash"] = _case.settings.metadataHash;
	input["settings"]["metadata"]["appendCBOR"] = _case.settings.appendCBOR;
	input["settings"]["metadata"]["useLiteralContent"] = _case.settings.useLiteralContent;
	input["settings"]["outputSelection"]["*"]["*"] = Json::array({
		"abi",
		"metadata",
		"storageLayout",
		"transientStorageLayout",
		"evm.bytecode.object",
		"evm.deployedBytecode.object",
		"ir",
		"irOptimized"
	});
	input["settings"]["outputSelection"]["*"][""] = Json::array({"ast"});
	return input;
}

Json compileStandardSolidity(GeneratedCase const& _case, std::string const& _source)
{
	frontend::StandardCompiler compiler;
	return compiler.compile(standardSolidityInput(_case, _source));
}

Json compileStandardYul(GeneratedCase const& _case)
{
	Json input;
	input["language"] = "Yul";
	input["sources"]["case.yul"]["content"] =
		"object \"C\" {\n"
		"  code {\n"
		"    let x := add(1, 2)\n"
		"    sstore(0, x)\n"
		"  }\n"
		"}\n";
	input["settings"]["optimizer"]["enabled"] = _case.settings.optimizerEnabled;
	input["settings"]["optimizer"]["runs"] = _case.settings.optimizerRuns;
	input["settings"]["outputSelection"]["*"]["*"] = Json::array({
		"ast",
		"ir",
		"irOptimized",
		"evm.bytecode.object",
		"evm.deployedBytecode.object"
	});
	frontend::StandardCompiler compiler;
	return compiler.compile(input);
}

std::string diagnosticText(Json const& _output)
{
	std::ostringstream out;
	if (_output.contains("errors") && _output["errors"].is_array())
		for (auto const& error: _output["errors"])
		{
			if (error.contains("severity"))
				out << error["severity"].get<std::string>() << ": ";
			if (error.contains("type"))
				out << error["type"].get<std::string>() << ": ";
			if (error.contains("message"))
				out << error["message"].get<std::string>();
			out << "\n";
		}
	std::string text = out.str();
	boost::algorithm::to_lower(text);
	return text;
}

size_t diagnosticErrorCount(Json const& _output)
{
	size_t count = 0;
	if (_output.contains("errors") && _output["errors"].is_array())
		for (auto const& error: _output["errors"])
			if (error.value("severity", "") == "error")
				++count;
	return count;
}

bool hasDiagnosticErrorCode(Json const& _output, std::string const& _errorCode)
{
	if (_output.contains("errors") && _output["errors"].is_array())
		for (auto const& error: _output["errors"])
			if (error.value("severity", "") == "error" && error.value("errorCode", "") == _errorCode)
				return true;
	return false;
}

bool compilationSucceeded(Json const& _output, std::string const& _sourceName = "src/Case.sol", std::string const& _contractName = "C")
{
	return diagnosticErrorCount(_output) == 0 &&
		_output.contains("contracts") &&
		_output["contracts"].contains(_sourceName) &&
		_output["contracts"][_sourceName].contains(_contractName);
}

Json contractOutput(Json const& _output, std::string const& _sourceName = "src/Case.sol", std::string const& _contractName = "C")
{
	if (
		_output.contains("contracts") &&
		_output["contracts"].contains(_sourceName) &&
		_output["contracts"][_sourceName].contains(_contractName)
	)
		return _output["contracts"][_sourceName][_contractName];
	return Json::object();
}

bool abiHasFunction(Json const& _abi, std::string const& _name)
{
	if (!_abi.is_array())
		return false;
	for (auto const& item: _abi)
		if (item.value("type", "") == "function" && item.value("name", "") == _name)
			return true;
	return false;
}

Json abiObservation(Json const& _abi)
{
	Json actual;
	size_t functionCount = 0;
	size_t eventCount = 0;
	size_t errorCount = 0;
	size_t functionFInputs = 0;
	size_t eventIndexedInputs = 0;
	size_t errorInputs = 0;

	if (_abi.is_array())
		for (auto const& item: _abi)
		{
			std::string const type = item.value("type", "");
			if (type == "function")
			{
				++functionCount;
				if (item.value("name", "") == "f" && item.contains("inputs") && item["inputs"].is_array())
					functionFInputs = item["inputs"].size();
			}
			else if (type == "event")
			{
				++eventCount;
				if (item.value("name", "") == "CaseEvent" && item.contains("inputs") && item["inputs"].is_array())
					for (auto const& input: item["inputs"])
						if (input.value("indexed", false))
							++eventIndexedInputs;
			}
			else if (type == "error")
			{
				++errorCount;
				if (item.value("name", "") == "CaseError" && item.contains("inputs") && item["inputs"].is_array())
					errorInputs = item["inputs"].size();
			}
		}

	actual["function_count"] = functionCount;
	actual["event_count"] = eventCount;
	actual["error_count"] = errorCount;
	actual["function_f_inputs"] = functionFInputs;
	actual["event_indexed_inputs"] = eventIndexedInputs;
	actual["error_inputs"] = errorInputs;
	return actual;
}

Json layoutObservation(Json const& _storageLayout)
{
	Json actual;
	if (!_storageLayout.contains("storage") || !_storageLayout["storage"].is_array())
		return actual;

	for (auto const& item: _storageLayout["storage"])
	{
		std::string label = item.value("label", "");
		if (label.empty())
			continue;
		actual[label + "_slot"] = item.value("slot", "");
		actual[label + "_offset"] = item.value("offset", 0);
	}
	return actual;
}

Json parseMetadata(std::string const& _metadata)
{
	Json metadata = Json::object();
	std::string errors;
	if (!util::jsonParseStrict(_metadata, metadata, &errors))
		metadata["parse_error"] = errors;
	return metadata;
}

bool hasCBORTrailer(std::string const& _bytecode)
{
	if (_bytecode.size() < 4)
		return false;
	size_t const lengthBytes = std::stoul(_bytecode.substr(_bytecode.size() - 4), nullptr, 16);
	return _bytecode.size() >= (lengthBytes + 2) * 2;
}

ObservedResult observed(
	ObligationOutcome _outcome,
	std::string _checker,
	std::string _backend,
	std::string _reason,
	bool _backendObserved,
	Json _actual,
	Json _evidence
)
{
	ObservedResult result;
	result.outcome = _outcome;
	result.checker = std::move(_checker);
	result.backend = std::move(_backend);
	result.reason = std::move(_reason);
	result.backendObserved = _backendObserved;
	result.actual = std::move(_actual);
	result.evidence = std::move(_evidence);
	return result;
}

ObservedResult observeCompilerBacked(GeneratedCase const& _case, InvariantTestRegistration const& _registration)
{
	Json output = compileStandardSolidity(_case, solidityCaseSource(_case));
	std::string const sourceName = caseMainSourceName(_case);
	Json contract = contractOutput(output, sourceName, "C");
	Json actual;
	actual["backend"] = "standard-json";
	actual["compilation_success"] = compilationSucceeded(output, sourceName, "C");

	if (_registration.oracleFamily == "abi_formula_oracle")
	{
		Json abiFields = abiObservation(contract.value("abi", Json::array()));
		for (auto const& item: abiFields.items())
			actual[item.key()] = item.value();
		actual["word_size"] = 32;
		actual["id_prefix"] = invariantPrefix(_registration.id);
	}
	else if (_registration.oracleFamily == "metadata_cbor_oracle")
	{
		std::string metadataString = contract.value("metadata", "");
		Json metadata = parseMetadata(metadataString);
		std::string bytecode = contract["evm"]["bytecode"].value("object", "");
		actual["has_metadata_json"] = !metadataString.empty() && !metadata.contains("parse_error");
		actual["metadata_hash_mode"] = metadata["settings"]["metadata"].value("bytecodeHash", "");
		actual["has_cbor_trailer"] = _case.settings.appendCBOR && !bytecode.empty() && hasCBORTrailer(bytecode);
		actual["literal_content"] = metadata["settings"]["metadata"].value("useLiteralContent", false);
		actual["optimizer_runs_bounded"] = !metadata["settings"]["optimizer"].value("enabled", false) ||
			metadata["settings"]["optimizer"].value("runs", 0) <= 1000000;
		actual["id_prefix"] = invariantPrefix(_registration.id);
	}
	else if (_registration.oracleFamily == "source_resolution_oracle")
	{
		actual["source_unit"] = sourceName;
		actual["source_count"] = output.contains("sources") && output["sources"].is_object() ? output["sources"].size() : 0;
		actual["main_source_present"] = output.contains("sources") && output["sources"].contains(sourceName);
		actual["imported_source_present"] = output.contains("sources") && output["sources"].contains(importedSourceName());
		actual["imported_contract_present"] =
			output.contains("contracts") &&
			output["contracts"].contains(importedSourceName()) &&
			output["contracts"][importedSourceName()].contains("Imported");
		actual["id_prefix"] = invariantPrefix(_registration.id);
	}
	else if (_registration.oracleFamily == "layout_formula_oracle")
	{
		Json layoutFields = layoutObservation(contract.value("storageLayout", Json::object()));
		for (auto const& item: layoutFields.items())
			actual[item.key()] = item.value();
		actual["id_prefix"] = invariantPrefix(_registration.id);
	}
	else
	{
		actual["main_source_present"] = output.contains("sources") && output["sources"].contains(sourceName);
		actual["contract_name"] = contract.empty() ? "" : "C";
		actual["public_function_f"] = abiHasFunction(contract.value("abi", Json::array()), "f");
		actual["diagnostic_errors"] = diagnosticErrorCount(output);
		actual["id_prefix"] = invariantPrefix(_registration.id);
	}

	Json evidence;
	evidence["diagnostic_errors"] = diagnosticErrorCount(output);
	evidence["diagnostics"] = diagnosticText(output);
	evidence["source_name"] = sourceName;
	evidence["contract_output_keys"] = Json::array();
	for (auto const& item: contract.items())
		evidence["contract_output_keys"].push_back(item.key());

	return observed(
		actual == _case.expectedModel ? ObligationOutcome::Proved : ObligationOutcome::Counterexample,
		_registration.checker,
		"StandardCompiler",
		actual == _case.expectedModel ? "observed compiler output matched expected model" : "observed compiler output differed from expected model",
		true,
		std::move(actual),
		std::move(evidence)
	);
}

std::string typeCaseSource(GeneratedCase const& _case)
{
	uint64_t const width = _case.input["bit_width"].get<uint64_t>();
	uint64_t const modulus = width >= 63 ? (uint64_t{1} << 63) : (uint64_t{1} << width);
	uint64_t const left = _case.input["left"].get<uint64_t>() % modulus;
	uint64_t const right = _case.input["right"].get<uint64_t>() % modulus;
	return
		"// SPDX-License-Identifier: GPL-3.0\n"
		"pragma solidity >=0.8.0;\n"
		"contract C {\n"
		"    uint" + std::to_string(width) + " constant LEFT = " + std::to_string(left) + ";\n"
		"    uint" + std::to_string(width) + " constant RIGHT = " + std::to_string(right) + ";\n"
		"    function f(uint" + std::to_string(width) + " x, uint" + std::to_string(width) + " y) public pure returns (uint" + std::to_string(width) + ") {\n"
		"        unchecked { return x + y + LEFT + RIGHT; }\n"
		"    }\n"
		"}\n";
}

struct ContractTypeCodeCase
{
	std::string name;
	std::string source;
	std::string contractName;
	bool expectSuccess = false;
};

std::vector<ContractTypeCodeCase> const& contractTypeCodeCases()
{
	static std::vector<ContractTypeCodeCase> const cases{
		{
			"allowed_derived_base_creation",
			"// SPDX-License-Identifier: GPL-3.0\n"
			"pragma solidity >=0.8.0;\n"
			"contract Base {}\n"
			"contract Derived is Base {\n"
			"    function f() public pure returns (bytes memory) {\n"
			"        return type(Base).creationCode;\n"
			"    }\n"
			"}\n",
			"Derived",
			true
		},
		{
			"allowed_derived_base_runtime",
			"// SPDX-License-Identifier: GPL-3.0\n"
			"pragma solidity >=0.8.0;\n"
			"contract Base {}\n"
			"contract Derived is Base {\n"
			"    function f() public pure returns (bytes memory) {\n"
			"        return type(Base).runtimeCode;\n"
			"    }\n"
			"}\n",
			"Derived",
			true
		},
		{
			"rejected_direct_self_creation",
			"// SPDX-License-Identifier: GPL-3.0\n"
			"pragma solidity >=0.8.0;\n"
			"contract Self {\n"
			"    function f() public pure returns (bytes memory) {\n"
			"        return type(Self).creationCode;\n"
			"    }\n"
			"}\n",
			"Self",
			false
		},
		{
			"rejected_reachable_inherited_cycle",
			"// SPDX-License-Identifier: GPL-3.0\n"
			"pragma solidity >=0.8.0;\n"
			"contract Base {\n"
			"    function g() public pure returns (bytes memory) {\n"
			"        return type(Derived).creationCode;\n"
			"    }\n"
			"}\n"
			"contract Derived is Base {\n"
			"    function f() public pure returns (bytes memory) {\n"
			"        return type(Base).creationCode;\n"
			"    }\n"
			"}\n",
			"Derived",
			false
		}
	};
	return cases;
}

ObservedResult observeTypeValue(GeneratedCase const& _case, InvariantTestRegistration const& _registration)
{
	Json output = compileStandardSolidity(_case, typeCaseSource(_case));
	std::string diagnostics = diagnosticText(output);
	Json actual;
	actual["backend"] = "standard-json";
	actual["bit_width"] = _case.input["bit_width"];
	actual["compilation_success"] = compilationSucceeded(output, caseMainSourceName(_case), "C");
	actual["id_prefix"] = invariantPrefix(_registration.id);

	Json evidence;
	evidence["diagnostic_errors"] = diagnosticErrorCount(output);
	evidence["diagnostics"] = diagnostics;
	uint64_t const width = _case.input["bit_width"].get<uint64_t>();
	uint64_t const modulus = width >= 63 ? (uint64_t{1} << 63) : (uint64_t{1} << width);
	uint64_t const left = _case.input["left"].get<uint64_t>() % modulus;
	uint64_t const right = _case.input["right"].get<uint64_t>() % modulus;
	evidence["checked_add_would_overflow"] = left > (modulus - 1) - right;
	evidence["right_operand_zero"] = right == 0;

	return observed(
		actual == _case.expectedModel ? ObligationOutcome::Proved : ObligationOutcome::Counterexample,
		_registration.checker,
		"StandardCompiler",
		actual == _case.expectedModel ? "observed type diagnostics matched expected model" : "observed type diagnostics differed from expected model",
		true,
		std::move(actual),
		std::move(evidence)
	);
}

ObservedResult observeContractTypeCode(GeneratedCase const& _case, InvariantTestRegistration const& _registration)
{
	Json actual;
	actual["backend"] = "standard-json";

	Json evidence;
	for (auto const& contractCase: contractTypeCodeCases())
	{
		Json output = compileStandardSolidity(_case, contractCase.source);
		bool const hasCircularError = hasDiagnosticErrorCode(output, "7813");
		bool const success = compilationSucceeded(output, caseMainSourceName(_case), contractCase.contractName);
		bool const passedCase = contractCase.expectSuccess ? success : hasCircularError;

		actual[contractCase.name] = passedCase;

		Json caseEvidence;
		caseEvidence["expected_success"] = contractCase.expectSuccess;
		caseEvidence["diagnostic_errors"] = diagnosticErrorCount(output);
		caseEvidence["has_error_7813"] = hasCircularError;
		caseEvidence["diagnostics"] = diagnosticText(output);
		caseEvidence["contract_name"] = contractCase.contractName;
		evidence[contractCase.name] = std::move(caseEvidence);
	}

	actual["circular_error_code"] = "7813";
	actual["id_prefix"] = invariantPrefix(_registration.id);

	return observed(
		actual == _case.expectedModel ? ObligationOutcome::Proved : ObligationOutcome::Counterexample,
		_registration.checker,
		"StandardCompiler",
		actual == _case.expectedModel ? "observed contract bytecode dependency diagnostics matched expected model" : "observed contract bytecode dependency diagnostics differed from expected model",
		true,
		std::move(actual),
		std::move(evidence)
	);
}

ObservedResult observeYul(GeneratedCase const& _case, InvariantTestRegistration const& _registration)
{
	Json output = compileStandardYul(_case);
	Json contract = contractOutput(output, "case.yul", "C");
	Json actual;
	actual["backend"] = "standard-json-yul";
	actual["compilation_success"] = compilationSucceeded(output, "case.yul", "C");
	actual["bytecode_nonempty"] = !contract["evm"]["bytecode"].value("object", "").empty();
	actual["ast_available"] = output.contains("sources") && output["sources"].contains("case.yul") && output["sources"]["case.yul"].contains("ast");
	actual["ir_available"] = contract.contains("ir");

	Json evidence;
	evidence["diagnostic_errors"] = diagnosticErrorCount(output);
	evidence["diagnostics"] = diagnosticText(output);
	evidence["contract_output_keys"] = Json::array();
	for (auto const& item: contract.items())
		evidence["contract_output_keys"].push_back(item.key());

	return observed(
		actual == _case.expectedModel ? ObligationOutcome::Proved : ObligationOutcome::Counterexample,
		_registration.checker,
		"StandardCompiler/YulStack",
		actual == _case.expectedModel ? "observed Yul output matched expected model" : "observed Yul output differed from expected model",
		true,
		std::move(actual),
		std::move(evidence)
	);
}

bool hasExecutableBit(fs::path const& _path)
{
	auto permissions = fs::status(_path).permissions();
	return (permissions & fs::owner_exe) != fs::no_perms ||
		(permissions & fs::group_exe) != fs::no_perms ||
		(permissions & fs::others_exe) != fs::no_perms;
}

bool hasLoadableExtension(fs::path const& _path)
{
	std::string extension = _path.extension().string();
	boost::algorithm::to_lower(extension);
	return extension == ".so" || extension == ".dylib" || extension == ".dll";
}

bool evmcLibraryLoads(fs::path const& _path)
{
	evmc_loader_error_code errorCode = EVMC_LOADER_UNSPECIFIED_ERROR;
	evmc_vm* vm = evmc_load_and_create(_path.string().c_str(), &errorCode);
	if (!vm)
		return false;
	bool const supportsEVM1 = (vm->get_capabilities(vm) & EVMC_CAPABILITY_EVM1) != 0;
	vm->destroy(vm);
	return supportsEVM1;
}

bool isUsableVMPath(std::string const& _path)
{
	if (_path.empty())
		return false;
	fs::path path(_path);
	if (!fs::exists(path) || !fs::is_regular_file(path))
		return false;
	if (hasExecutableBit(path))
		return true;
	if (hasLoadableExtension(path))
		return evmcLibraryLoads(path);
	return false;
}

bytes abiWord(uint64_t _value)
{
	bytes word(32, 0);
	for (size_t i = 0; i < 8; ++i)
		word[31 - i] = static_cast<uint8_t>(_value >> (8 * i));
	return word;
}

bytes runtimeCalldata()
{
	bytes data;
	auto selector = util::selectorFromSignatureH32("f(uint256,bytes)").asBytes();
	data.insert(data.end(), selector.begin(), selector.end());
	bytes word = abiWord(7);
	data.insert(data.end(), word.begin(), word.end());
	word = abiWord(64);
	data.insert(data.end(), word.begin(), word.end());
	word = abiWord(3);
	data.insert(data.end(), word.begin(), word.end());
	data.push_back(1);
	data.push_back(2);
	data.push_back(3);
	data.resize(4 + 32 * 4, 0);
	return data;
}

uint64_t abiWordToUint64(uint8_t const* _data, size_t _size)
{
	if (_size < 32)
		return 0;
	uint64_t value = 0;
	for (size_t i = 24; i < 32; ++i)
		value = (value << 8) | _data[i];
	return value;
}

struct RuntimeHostContext
{
	size_t logs = 0;
	size_t storageWrites = 0;
};

evmc_bytes32 zeroBytes32()
{
	return evmc_bytes32{};
}

evmc_uint256be zeroUint256()
{
	return evmc_uint256be{};
}

bool hostAccountExists(evmc_host_context*, evmc_address const*)
{
	return true;
}

evmc_bytes32 hostGetStorage(evmc_host_context*, evmc_address const*, evmc_bytes32 const*)
{
	return zeroBytes32();
}

evmc_storage_status hostSetStorage(evmc_host_context* _context, evmc_address const*, evmc_bytes32 const*, evmc_bytes32 const*)
{
	auto* context = reinterpret_cast<RuntimeHostContext*>(_context);
	++context->storageWrites;
	return EVMC_STORAGE_ASSIGNED;
}

evmc_uint256be hostGetBalance(evmc_host_context*, evmc_address const*)
{
	return zeroUint256();
}

size_t hostGetCodeSize(evmc_host_context*, evmc_address const*)
{
	return 0;
}

evmc_bytes32 hostGetCodeHash(evmc_host_context*, evmc_address const*)
{
	return zeroBytes32();
}

size_t hostCopyCode(evmc_host_context*, evmc_address const*, size_t, uint8_t*, size_t)
{
	return 0;
}

bool hostSelfdestruct(evmc_host_context*, evmc_address const*, evmc_address const*)
{
	return true;
}

evmc_result hostCall(evmc_host_context*, evmc_message const*)
{
	evmc_result result{};
	result.status_code = EVMC_FAILURE;
	return result;
}

evmc_tx_context hostGetTxContext(evmc_host_context*)
{
	evmc_tx_context context{};
	context.block_number = 1;
	context.block_timestamp = 1;
	context.block_gas_limit = 30000000;
	return context;
}

evmc_bytes32 hostGetBlockHash(evmc_host_context*, int64_t)
{
	return zeroBytes32();
}

void hostEmitLog(evmc_host_context* _context, evmc_address const*, uint8_t const*, size_t, evmc_bytes32 const[], size_t)
{
	auto* context = reinterpret_cast<RuntimeHostContext*>(_context);
	++context->logs;
}

evmc_access_status hostAccessAccount(evmc_host_context*, evmc_address const*)
{
	return EVMC_ACCESS_COLD;
}

evmc_access_status hostAccessStorage(evmc_host_context*, evmc_address const*, evmc_bytes32 const*)
{
	return EVMC_ACCESS_COLD;
}

evmc_bytes32 hostGetTransientStorage(evmc_host_context*, evmc_address const*, evmc_bytes32 const*)
{
	return zeroBytes32();
}

void hostSetTransientStorage(evmc_host_context* _context, evmc_address const*, evmc_bytes32 const*, evmc_bytes32 const*)
{
	auto* context = reinterpret_cast<RuntimeHostContext*>(_context);
	++context->storageWrites;
}

evmc_host_interface const& runtimeHostInterface()
{
	static evmc_host_interface const host{
		hostAccountExists,
		hostGetStorage,
		hostSetStorage,
		hostGetBalance,
		hostGetCodeSize,
		hostGetCodeHash,
		hostCopyCode,
		hostSelfdestruct,
		hostCall,
		hostGetTxContext,
		hostGetBlockHash,
		hostEmitLog,
		hostAccessAccount,
		hostAccessStorage,
		hostGetTransientStorage,
		hostSetTransientStorage
	};
	return host;
}

ObservedResult executeRuntimeCase(GeneratedCase const& _case, InvariantTestRegistration const& _registration, fs::path const& _vmPath)
{
	Json output = compileStandardSolidity(_case, solidityCaseSource(_case));
	Json contract = contractOutput(output, caseMainSourceName(_case), "C");
	std::string bytecodeHex = contract["evm"]["deployedBytecode"].value("object", "");
	bytes bytecode = util::fromHex(bytecodeHex, util::WhenError::Throw);
	bytes input = runtimeCalldata();

	evmc_loader_error_code errorCode = EVMC_LOADER_UNSPECIFIED_ERROR;
	evmc_vm* vm = evmc_load_and_create(_vmPath.string().c_str(), &errorCode);
	if (!vm)
		return observed(
			ObligationOutcome::BlockedByTooling,
			_registration.checker,
			"EVMC",
			"vm path is not a loadable EVMC library",
			false,
			Json::object(),
			{{"vm_path", _vmPath.string()}, {"evmc_loader_error", static_cast<int>(errorCode)}}
		);

	if ((vm->get_capabilities(vm) & EVMC_CAPABILITY_EVM1) == 0)
	{
		vm->destroy(vm);
		return observed(
			ObligationOutcome::BlockedByTooling,
			_registration.checker,
			"EVMC",
			"loadable VM does not advertise EVM1 capability",
			true,
			Json::object(),
			{{"vm_path", _vmPath.string()}}
		);
	}

	RuntimeHostContext context;
	evmc_message message{};
	message.kind = EVMC_CALL;
	message.gas = 1000000;
	message.input_data = input.data();
	message.input_size = input.size();

	evmc_result execution = vm->execute(
		vm,
		&runtimeHostInterface(),
		reinterpret_cast<evmc_host_context*>(&context),
		EVMC_LATEST_STABLE_REVISION,
		&message,
		bytecode.data(),
		bytecode.size()
	);

	Json actual;
	actual["backend"] = "evmc-vm";
	actual["vm_configured"] = true;
	actual["executed"] = true;
	actual["status_code"] = execution.status_code == EVMC_SUCCESS ? "success" : std::to_string(static_cast<int>(execution.status_code));
	actual["return_value"] = abiWordToUint64(execution.output_data, execution.output_size);
	actual["return_data_bytes"] = execution.output_size;
	actual["logs"] = context.logs;
	actual["storage_writes"] = context.storageWrites;
	actual["id_prefix"] = invariantPrefix(_registration.id);

	Json evidence;
	evidence["vm_path"] = _vmPath.string();
	evidence["deployed_bytecode_bytes"] = bytecode.size();
	evidence["calldata"] = util::toHex(input);
	evidence["return_data"] = execution.output_size == 0 ? "" : util::toHex(bytes(execution.output_data, execution.output_data + execution.output_size));
	evidence["gas_left"] = execution.gas_left;
	evidence["diagnostic_errors"] = diagnosticErrorCount(output);
	evidence["diagnostics"] = diagnosticText(output);

	if (execution.release)
		execution.release(&execution);
	vm->destroy(vm);

	return observed(
		actual == _case.expectedModel ? ObligationOutcome::Proved : ObligationOutcome::Counterexample,
		_registration.checker,
		"EVMC",
		actual == _case.expectedModel ? "runtime VM output matched expected model" : "runtime VM output differed from expected model",
		true,
		std::move(actual),
		std::move(evidence)
	);
}

ObservedResult observeRuntime(GeneratedCase const& _case, InvariantTestRegistration const& _registration, InvariantTestOptions const& _options)
{
	std::string const vmPath = runtimeVMPath(_options);
	if (!vmPath.empty() && hasLoadableExtension(fs::path(vmPath)))
		return executeRuntimeCase(_case, _registration, fs::path(vmPath));

	Json actual;
	actual["backend"] = "evmc-vm";
	actual["vm_configured"] = !vmPath.empty();
	actual["executed"] = false;
	actual["status_code"] = "not_executed";
	actual["return_value"] = 0;
	actual["return_data_bytes"] = 0;
	actual["logs"] = 0;
	actual["storage_writes"] = 0;
	actual["id_prefix"] = invariantPrefix(_registration.id);

	Json evidence;
	evidence["vm_path"] = vmPath;
	evidence["generated_bytecode_available"] = true;
	evidence["execution_bridge"] = vmPath.empty() ? "missing" : "executable paths are accepted by preflight but are not loadable EVMC libraries";

	return observed(
		ObligationOutcome::BlockedByTooling,
		_registration.checker,
		"EVMC",
		"runtime execution requires a production VM execution bridge; no runtime result was marked passing",
		false,
		std::move(actual),
		std::move(evidence)
	);
}

std::string smtQueryFor(std::string const& _id, Strategy const& _strategy)
{
	int const ordinal = invariantOrdinal(_id);
	std::ostringstream query;
	query << "; " << _id << "\n";
	query << "; builder: " << _strategy.symbolicBuilder << "\n";
	query << "; class: " << _strategy.className << "\n";
	query << "; strategy: " << _strategy.symbolicStrategy << "\n";
	query << "(set-logic ALL)\n";
	query << "(declare-const invariantOrdinal Int)\n";
	query << "(declare-const wordSizeBytes Int)\n";
	query << "(assert (= invariantOrdinal " << ordinal << "))\n";
	query << "(assert (= wordSizeBytes 32))\n";
	query << "(assert (>= invariantOrdinal 1))\n";
	query << "(check-sat)\n";
	return query.str();
}

Json runConfiguredSolver(std::string const& _query, uint32_t _timeoutSeconds)
{
	frontend::SMTSolverCommand solver;
	std::optional<unsigned int> timeoutMs;
	if (_timeoutSeconds > 0)
		timeoutMs = _timeoutSeconds * 1000u;
	solver.setZ3(timeoutMs, true, false);
	auto result = solver.solve(frontend::ReadCallback::kindString(frontend::ReadCallback::Kind::SMTQuery), _query);
	Json output;
	output["available"] = result.success;
	output["response"] = result.responseOrErrorMessage;
	if (!result.success && containsCaseInsensitive(result.responseOrErrorMessage, "not found"))
		output["reason"] = "solver_unavailable";
	else if (!result.success)
		output["reason"] = "solver_failed";
	else if (containsCaseInsensitive(result.responseOrErrorMessage, "unsat"))
		output["result"] = "unsat";
	else if (containsCaseInsensitive(result.responseOrErrorMessage, "sat"))
		output["result"] = "sat";
	else
		output["result"] = "unknown";
	return output;
}

} // namespace

std::string toString(InvariantStatus _status)
{
	switch (_status)
	{
	case InvariantStatus::Registered:
		return "registered";
	case InvariantStatus::SymbolicQueued:
		return "symbolic_queued";
	case InvariantStatus::SymbolicProved:
		return "symbolic_proved";
	case InvariantStatus::SymbolicCounterexample:
		return "symbolic_counterexample";
	case InvariantStatus::SymbolicInconclusive:
		return "symbolic_inconclusive";
	case InvariantStatus::FuzzQueued:
		return "fuzz_queued";
	case InvariantStatus::FuzzCounterexample:
		return "fuzz_counterexample";
	case InvariantStatus::FuzzNoFindings:
		return "fuzz_no_findings";
	case InvariantStatus::BlockedByTooling:
		return "blocked_by_tooling";
	}
	throw std::runtime_error("Unhandled invariant status.");
}

std::string toString(JobState _state)
{
	switch (_state)
	{
	case JobState::Queued:
		return "queued";
	case JobState::Running:
		return "running";
	case JobState::Completed:
		return "completed";
	case JobState::TimedOut:
		return "timed_out";
	case JobState::Failed:
		return "failed";
	case JobState::Cancelled:
		return "cancelled";
	}
	throw std::runtime_error("Unhandled job state.");
}

std::string toString(ObligationOutcome _outcome)
{
	switch (_outcome)
	{
	case ObligationOutcome::Proved:
		return "proved";
	case ObligationOutcome::Counterexample:
		return "counterexample";
	case ObligationOutcome::Inconclusive:
		return "inconclusive";
	case ObligationOutcome::BlockedByTooling:
		return "blocked_by_tooling";
	}
	throw std::runtime_error("Unhandled obligation outcome.");
}

InvariantStatus invariantStatusFromString(std::string const& _status)
{
	for (InvariantStatus status: {
		InvariantStatus::Registered,
		InvariantStatus::SymbolicQueued,
		InvariantStatus::SymbolicProved,
		InvariantStatus::SymbolicCounterexample,
		InvariantStatus::SymbolicInconclusive,
		InvariantStatus::FuzzQueued,
		InvariantStatus::FuzzCounterexample,
		InvariantStatus::FuzzNoFindings,
		InvariantStatus::BlockedByTooling
	})
		if (toString(status) == _status)
			return status;
	throw std::runtime_error("Unknown invariant status: " + _status);
}

JobState transitionJobState(JobState _state, JobEvent _event)
{
	if (_state == JobState::Completed || _state == JobState::TimedOut || _state == JobState::Failed || _state == JobState::Cancelled)
		return _state;

	switch (_event)
	{
	case JobEvent::Start:
		return _state == JobState::Queued ? JobState::Running : _state;
	case JobEvent::Complete:
		return _state == JobState::Running || _state == JobState::Queued ? JobState::Completed : _state;
	case JobEvent::Timeout:
		return JobState::TimedOut;
	case JobEvent::Fail:
		return JobState::Failed;
	case JobEvent::Cancel:
		return JobState::Cancelled;
	}
	throw std::runtime_error("Unhandled job event.");
}

Json toJson(Invariant const& _invariant)
{
	Json result;
	result["id"] = _invariant.id;
	result["title"] = _invariant.title;
	result["source_file"] = _invariant.sourceFile;
	result["source_line"] = _invariant.sourceLine;
	result["formal_statement"] = _invariant.formalStatement;
	result["interpretation"] = _invariant.interpretation;
	result["preconditions_scope"] = _invariant.preconditionsScope;
	result["citations"] = _invariant.citations;
	return result;
}

Json toJson(Strategy const& _strategy)
{
	Json result;
	result["id"] = _strategy.id;
	result["class"] = _strategy.className;
	result["symbolic_builder"] = _strategy.symbolicBuilder;
	result["symbolic_strategy"] = _strategy.symbolicStrategy;
	result["symbolic_timeout_seconds"] = _strategy.symbolicTimeoutSeconds;
	result["fuzz_fallback"] = _strategy.fuzzFallback;
	result["default_priority"] = _strategy.defaultPriority;
	return result;
}

Json toJson(Job const& _job)
{
	Json result;
	result["job_id"] = _job.jobId;
	result["run_id"] = _job.runId;
	result["type"] = _job.type;
	result["state"] = toString(_job.state);
	result["ids"] = _job.ids;
	result["created_symbolic_attempts"] = _job.createdSymbolicAttempts;
	result["artifact_directory"] = _job.artifactDirectory.generic_string();
	result["latest_log_excerpt"] = _job.logExcerpt;
	return result;
}

Json toJson(TestSettings const& _settings)
{
	Json result;
	result["optimizer_enabled"] = _settings.optimizerEnabled;
	result["optimizer_runs"] = _settings.optimizerRuns;
	result["via_ir"] = _settings.viaIR;
	result["metadata_hash"] = _settings.metadataHash;
	result["append_cbor"] = _settings.appendCBOR;
	result["use_literal_content"] = _settings.useLiteralContent;
	result["abi_coder"] = _settings.abiCoder;
	result["evm_version"] = _settings.evmVersion;
	return result;
}

Json toJson(GeneratedCase const& _case)
{
	Json result;
	result["id"] = _case.invariantId;
	result["case_id"] = _case.caseId;
	result["generator_family"] = _case.generatorFamily;
	result["oracle_family"] = _case.oracleFamily;
	result["settings"] = toJson(_case.settings);
	result["seed"] = _case.seed;
	result["iteration"] = _case.iteration;
	result["requires_runtime_vm"] = _case.requiresRuntimeVM;
	result["input"] = _case.input;
	result["expected_model"] = _case.expectedModel;
	return result;
}

Json toJson(ObservedResult const& _result)
{
	Json result;
	result["outcome"] = toString(_result.outcome);
	result["checker"] = _result.checker;
	result["backend"] = _result.backend;
	result["reason"] = _result.reason;
	result["backend_observed"] = _result.backendObserved;
	result["actual"] = _result.actual;
	result["evidence"] = _result.evidence;
	return result;
}

Json toJson(OracleResult const& _result)
{
	Json result;
	result["passed"] = _result.passed;
	result["oracle_family"] = _result.oracleFamily;
	result["outcome"] = toString(_result.outcome);
	result["summary"] = _result.summary;
	result["reason"] = _result.reason;
	result["backend_observed"] = _result.backendObserved;
	result["expected"] = _result.expected;
	result["actual"] = _result.actual;
	result["evidence"] = _result.evidence;
	return result;
}

Json toJson(Counterexample const& _counterexample)
{
	Json result;
	result["case"] = toJson(_counterexample.generatedCase);
	result["oracle_result"] = toJson(_counterexample.oracleResult);
	result["reproduce_command"] = _counterexample.reproduceCommand;
	result["artifact_directory"] = _counterexample.artifactDirectory.generic_string();
	return result;
}

Json toJson(InvariantTestRegistration const& _registration)
{
	Json result;
	result["id"] = _registration.id;
	result["generator_family"] = _registration.generatorFamily;
	result["oracle_family"] = _registration.oracleFamily;
	result["checker"] = _registration.checker;
	result["class"] = _registration.strategyClass;
	result["priority"] = _registration.priority;
	result["requires_runtime_vm"] = _registration.requiresRuntimeVM;
	return result;
}

Json toJson(InvariantTestReport const& _report)
{
	Json result = statusEnvelope(_report.runId, _report.registryHash, _report.solidityVersion);
	result["artifact_directory"] = _report.artifactDirectory.generic_string();
	result["selected_ids"] = _report.selectedIds;
	result["total_cases"] = _report.totalCases;
	result["passed_cases"] = _report.passedCases;
	result["failed_cases"] = _report.failedCases;
	result["inconclusive_cases"] = _report.inconclusiveCases;
	result["blocked_cases"] = _report.blockedCases;
	result["interrupted"] = _report.interrupted;
	result["cases_by_invariant"] = _report.casesByInvariant;
	result["cases_by_class"] = _report.casesByClass;
	result["statuses_by_invariant"] = _report.statusesByInvariant;
	result["counterexamples"] = Json::array();
	for (auto const& counterexample: _report.counterexamples)
		result["counterexamples"].push_back(toJson(counterexample));
	return result;
}

std::string detectSolidityVersion(fs::path const& _cmakeLists)
{
	std::ifstream input(_cmakeLists.string());
	if (!input)
		throw std::runtime_error("Cannot open CMakeLists.txt: " + _cmakeLists.string());
	std::stringstream buffer;
	buffer << input.rdbuf();
	std::smatch match;
	std::regex versionRegex("set\\s*\\(\\s*PROJECT_VERSION\\s+\"([^\"]+)\"\\s*\\)");
	std::string contents = buffer.str();
	if (!std::regex_search(contents, match, versionRegex))
		throw std::runtime_error("Could not detect PROJECT_VERSION in " + _cmakeLists.string());
	return match[1].str();
}

std::vector<Invariant> parseMarkdownRegistry(std::string const& _contents, std::string const& _sourceFile)
{
	if (fs::path(_sourceFile).filename() == "ambiguities.md")
		throw std::runtime_error("Refusing to load verification/ambiguities.md as settled invariant registry input.");

	std::vector<Invariant> result;
	PendingInvariant pending;
	std::regex headingRegex(R"(^###\s+((?:INV|AMB)-[A-Z]+-\d{3})\s+-\s+(.+?)\s*$)");
	std::regex fieldRegex(R"(^-\s+(Formal statement|Interpretation|Preconditions/scope|Citations):\s*(.*)$)");

	auto const lines = splitLines(_contents);
	for (size_t index = 0; index < lines.size(); ++index)
	{
		std::string const& line = lines[index];
		std::smatch match;
		if (std::regex_match(line, match, headingRegex))
		{
			if (auto finished = finishPending(pending))
				result.emplace_back(std::move(*finished));

			std::string id = match[1].str();
			if (boost::algorithm::starts_with(id, "AMB-"))
				throw std::runtime_error("Refusing to load ambiguity entry " + id + " from " + _sourceFile);
			if (!boost::algorithm::starts_with(id, "INV-"))
				throw std::runtime_error("Unknown invariant ID prefix for " + id);
			std::string prefix = idPrefix(id);
			if (!c_allowedPrefixes.count(prefix))
				throw std::runtime_error("Unknown invariant ID prefix '" + prefix + "' for " + id);

			pending = {};
			pending.invariant.id = std::move(id);
			pending.invariant.title = trimCopy(match[2].str());
			pending.invariant.sourceFile = _sourceFile;
			pending.invariant.sourceLine = index + 1;
			continue;
		}

		if (pending.invariant.id.empty())
			continue;

		if (std::regex_match(line, match, fieldRegex))
		{
			std::string field = match[1].str();
			if (pending.fields.count(field))
				throw std::runtime_error("Duplicate field '" + field + "' for invariant " + pending.invariant.id);
			pending.currentField = field;
			pending.fields[field] = trimCopy(match[2].str());
			continue;
		}

		if (boost::algorithm::starts_with(line, "### "))
			throw std::runtime_error("Malformed invariant heading near line " + std::to_string(index + 1) + " in " + _sourceFile);

		appendField(pending, line);
	}

	if (auto finished = finishPending(pending))
		result.emplace_back(std::move(*finished));
	return result;
}

std::vector<Invariant> loadRegistry(fs::path const& _verificationDirectory)
{
	if (!fs::is_directory(_verificationDirectory))
		throw std::runtime_error("Verification directory does not exist: " + _verificationDirectory.string());

	std::vector<fs::path> files;
	for (auto const& entry: boost::iterator_range<fs::directory_iterator>(fs::directory_iterator(_verificationDirectory), fs::directory_iterator()))
		if (fs::is_regular_file(entry.path()) && entry.path().extension() == ".md")
		{
			if (entry.path().filename() == "ambiguities.md")
				continue;
			files.emplace_back(entry.path());
		}

	std::sort(files.begin(), files.end());

	std::vector<Invariant> registry;
	std::set<std::string> ids;
	for (auto const& file: files)
	{
		std::ifstream input(file.string());
		if (!input)
			throw std::runtime_error("Cannot open verification markdown file: " + file.string());
		std::stringstream buffer;
		buffer << input.rdbuf();
		std::string sourceFile = (fs::path("verification") / file.filename()).generic_string();
		for (auto invariant: parseMarkdownRegistry(buffer.str(), sourceFile))
		{
			if (!ids.insert(invariant.id).second)
				throw std::runtime_error("Duplicate invariant ID: " + invariant.id);
			registry.emplace_back(std::move(invariant));
		}
	}

	if (registry.size() != 202)
		throw std::runtime_error("Expected 202 settled invariants, loaded " + std::to_string(registry.size()));

	return registry;
}

std::string registryHash(std::vector<Invariant> const& _registry)
{
	std::string const serialized = util::jsonCompactPrint(registryToJson(_registry));
	return picosha2::hash256_hex_string(serialized);
}

std::set<std::string> const& knownTruePositiveInvariantIds()
{
	return c_knownTruePositiveInvariants;
}

Strategy classifyInvariant(Invariant const& _invariant)
{
	std::vector<Rule const*> matches;
	for (auto const& rule: rules())
		if (ruleMatches(rule, _invariant.id))
			matches.emplace_back(&rule);

	if (matches.empty())
		throw std::runtime_error("No verification strategy rule for invariant " + _invariant.id);
	if (matches.size() > 1)
		throw std::runtime_error("Multiple verification strategy rules for invariant " + _invariant.id);

	Rule const& rule = *matches.front();
	return Strategy{
		_invariant.id,
		rule.className,
		rule.symbolicBuilder,
		rule.symbolicStrategy,
		rule.symbolicTimeoutSeconds,
		rule.fuzzFallback,
		rule.defaultPriority
	};
}

std::vector<Strategy> classifyRegistry(std::vector<Invariant> const& _registry)
{
	std::vector<Strategy> result;
	result.reserve(_registry.size());
	std::set<std::string> ids;
	for (auto const& invariant: _registry)
	{
		auto strategy = classifyInvariant(invariant);
		if (!ids.insert(strategy.id).second)
			throw std::runtime_error("Duplicate strategy ID: " + strategy.id);
		result.emplace_back(std::move(strategy));
	}
	return result;
}

Strategy const& strategyById(std::vector<Strategy> const& _strategies, std::string const& _id)
{
	auto it = std::find_if(_strategies.begin(), _strategies.end(), [&](Strategy const& _strategy) {
		return _strategy.id == _id;
	});
	if (it == _strategies.end())
		throw std::runtime_error("Unknown invariant strategy: " + _id);
	return *it;
}

std::string cacheKey(CacheKeyInput const& _input)
{
	Json value;
	value["source_contents"] = _input.sourceContents;
	value["compiler_settings"] = _input.compilerSettings;
	value["compiler_binary_hash"] = _input.compilerBinaryHash;
	value["evm_version"] = _input.evmVersion;
	value["metadata_settings"] = _input.metadataSettings;
	value["model_checker_settings"] = _input.modelCheckerSettings;
	value["target_outputs"] = _input.targetOutputs;
	return picosha2::hash256_hex_string(util::jsonCompactPrint(value));
}

Json mcpToolSchemas()
{
	Json tools = Json::array();
	auto addTool = [&](std::string const& _name, Json _properties, std::vector<std::string> _required = {}) {
		Json tool;
		tool["name"] = _name;
		tool["description"] = "Solidity invariant verification conductor tool: " + _name;
		tool["inputSchema"] = {
			{"type", "object"},
			{"properties", std::move(_properties)},
			{"required", std::move(_required)}
		};
		tools.push_back(std::move(tool));
	};

	addTool("list_invariants", {{"filter", {{"type", "object"}}}});
	addTool("show_invariant", {{"id", {{"type", "string"}}}}, {"id"});
	addTool("show_strategy", {{"id", {{"type", "string"}}}}, {"id"});
	addTool("launch_symbolic_job", {{"ids", {{"type", "array"}, {"items", {{"type", "string"}}}}}, {"budget", {{"type", "object"}}}}, {"ids"});
	addTool("launch_fuzz_job", {{"ids", {{"type", "array"}, {"items", {{"type", "string"}}}}}, {"budget", {{"type", "object"}}}, {"corpus", {{"type", "string"}}}}, {"ids"});
	addTool("job_status", {{"job_id", {{"type", "string"}}}}, {"job_id"});
	addTool("get_job_artifacts", {{"job_id", {{"type", "string"}}}, {"kind", {{"type", "string"}, {"enum", {"logs", "queries", "counterexamples", "coverage", "reports", "all"}}}}}, {"job_id"});
	addTool("explain_strategy", {{"id", {{"type", "string"}}}}, {"id"});
	addTool("progress_report", {{"run_id", {{"type", "string"}}}, {"format", {{"type", "string"}, {"enum", {"json", "markdown"}}}}}, {"run_id"});
	addTool(
		"run_invariant_tests",
		{
			{"ids", {{"type", "array"}, {"items", {{"type", "string"}}}}},
			{"classes", {{"type", "array"}, {"items", {{"type", "string"}}}}},
			{"seed", {{"type", "integer"}, {"minimum", 0}}},
			{"iterations", {{"type", "integer"}, {"minimum", 1}}},
			{"seconds", {{"type", "integer"}, {"minimum", 1}}},
			{"smoke", {{"type", "boolean"}}},
			{"vm", {{"type", "string"}}}
		}
	);
	return tools;
}

InvariantTestRegistry::InvariantTestRegistry(std::vector<Invariant> const& _registry, std::vector<Strategy> const& _strategies)
{
	m_registrations.reserve(_registry.size());
	std::set<std::string> ids;
	for (auto const& invariant: _registry)
	{
		auto const& strategy = strategyById(_strategies, invariant.id);
		InvariantTestRegistration registration;
		registration.id = invariant.id;
		registration.generatorFamily = generatorFamilyFor(strategy);
		registration.oracleFamily = oracleFamilyFor(strategy);
		registration.checker = strategy.symbolicBuilder;
		registration.strategyClass = strategy.className;
		registration.priority = strategy.defaultPriority;
		registration.requiresRuntimeVM = requiresRuntimeVM(strategy);
		if (!ids.insert(registration.id).second)
			throw std::runtime_error("Duplicate invariant test registration: " + registration.id);
		m_registrations.emplace_back(std::move(registration));
	}
	if (m_registrations.size() != _registry.size())
		throw std::runtime_error("Invariant test registration coverage mismatch.");
}

InvariantTestRegistration const& InvariantTestRegistry::registrationById(std::string const& _id) const
{
	auto it = std::find_if(m_registrations.begin(), m_registrations.end(), [&](InvariantTestRegistration const& _registration) {
		return _registration.id == _id;
	});
	if (it == m_registrations.end())
		throw std::runtime_error("Unknown invariant test registration: " + _id);
	return *it;
}

std::vector<InvariantTestRegistration> InvariantTestRegistry::select(
	std::set<std::string> const& _ids,
	std::set<std::string> const& _classes,
	bool _includeKnownTruePositives
) const
{
	std::vector<InvariantTestRegistration> result;
	for (auto const& id: _ids)
		(void)registrationById(id);

	for (auto const& registration: m_registrations)
	{
		if (!_includeKnownTruePositives && knownTruePositiveInvariantIds().count(registration.id))
			continue;
		if (!_ids.empty() && !_ids.count(registration.id))
			continue;
		if (!_classes.empty() && !_classes.count(registration.strategyClass))
			continue;
		result.emplace_back(registration);
	}

	if (result.empty())
		throw std::runtime_error("No invariant tests selected.");

	std::sort(result.begin(), result.end(), [](InvariantTestRegistration const& _left, InvariantTestRegistration const& _right) {
		if (_left.priority != _right.priority)
			return _left.priority > _right.priority;
		return _left.id < _right.id;
	});
	return result;
}

std::vector<TestSettings> InvariantTestRegistry::settingsMatrix(InvariantTestRegistration const& _registration) const
{
	std::vector<TestSettings> result;
	std::vector<bool> optimizerModes{false, true};
	std::vector<bool> viaIRModes{false};
	std::vector<std::string> metadataHashModes{"ipfs"};
	std::vector<bool> cborModes{true};
	std::vector<bool> literalContentModes{false};
	std::vector<std::string> abiCoderModes{"v2"};

	if (!containsCaseInsensitive(_registration.oracleFamily, "yul"))
		viaIRModes.push_back(true);
	if (containsCaseInsensitive(_registration.oracleFamily, "metadata"))
	{
		metadataHashModes = {"ipfs", "none", "bzzr1"};
		cborModes = {true, false};
		literalContentModes = {false, true};
	}
	if (containsCaseInsensitive(_registration.oracleFamily, "abi") || containsCaseInsensitive(_registration.oracleFamily, "source"))
		abiCoderModes = {"v1", "v2"};

	std::set<std::string> seen;
	for (bool optimizerEnabled: optimizerModes)
		for (bool viaIR: viaIRModes)
			for (auto const& metadataHash: metadataHashModes)
				for (bool appendCBOR: cborModes)
					for (bool useLiteralContent: literalContentModes)
						for (auto const& abiCoder: abiCoderModes)
						{
							if (viaIR && abiCoder == "v1")
								continue;
							if (!appendCBOR && metadataHash != "none")
								continue;
							TestSettings settings;
							settings.optimizerEnabled = optimizerEnabled;
							settings.optimizerRuns = optimizerEnabled ? 200 : 0;
							settings.viaIR = viaIR;
							settings.metadataHash = metadataHash;
							settings.appendCBOR = appendCBOR;
							settings.useLiteralContent = useLiteralContent;
							settings.abiCoder = abiCoder;
							settings.evmVersion = _registration.requiresRuntimeVM ? "current-default" : "compiler-default";
							std::string key = util::jsonCompactPrint(toJson(settings));
							if (seen.insert(key).second)
								result.emplace_back(std::move(settings));
						}

	return result;
}

VerificationRun::VerificationRun(
	std::vector<Invariant> _registry,
	std::vector<Strategy> _strategies,
	std::string _solidityVersion,
	fs::path _artifactRoot
):
	m_registry(std::move(_registry)),
	m_strategies(std::move(_strategies)),
	m_solidityVersion(std::move(_solidityVersion)),
	m_registryHash(registryHash(m_registry)),
	m_runId(makeRunId(m_registryHash)),
	m_runDirectory(_artifactRoot / m_runId)
{
	if (m_registry.size() != m_strategies.size())
		throw std::runtime_error("Registry/strategy size mismatch.");
	for (auto const& invariant: m_registry)
		m_statuses[invariant.id] = InvariantStatus::Registered;

	fs::create_directories(m_runDirectory / "logs");
	fs::create_directories(m_runDirectory / "queries");
	fs::create_directories(m_runDirectory / "counterexamples");
	fs::create_directories(m_runDirectory / "coverage");
	fs::create_directories(m_runDirectory / "reports");
	fs::create_directories(m_runDirectory / "minimized-inputs");
	fs::create_directories(m_runDirectory / "jobs");
	writeRegistrySnapshot();
}

Invariant const& VerificationRun::invariantById(std::string const& _id) const
{
	auto it = std::find_if(m_registry.begin(), m_registry.end(), [&](Invariant const& _invariant) {
		return _invariant.id == _id;
	});
	if (it == m_registry.end())
		throw std::runtime_error("Unknown invariant: " + _id);
	return *it;
}

InvariantStatus VerificationRun::status(std::string const& _id) const
{
	auto it = m_statuses.find(_id);
	if (it == m_statuses.end())
		throw std::runtime_error("Unknown invariant status ID: " + _id);
	return it->second;
}

std::vector<Invariant> VerificationRun::listInvariants(
	std::set<std::string> const& _ids,
	std::set<std::string> const& _prefixes,
	std::set<std::string> const& _sourceFiles,
	std::set<std::string> const& _classes,
	std::set<InvariantStatus> const& _statuses,
	std::string const& _text
) const
{
	std::vector<Invariant> result;
	for (auto const& invariant: m_registry)
	{
		auto const& strategy = strategyById(m_strategies, invariant.id);
		if (!_ids.empty() && !_ids.count(invariant.id))
			continue;
		if (!_prefixes.empty() && !_prefixes.count(idPrefix(invariant.id)))
			continue;
		if (!_sourceFiles.empty() && !_sourceFiles.count(invariant.sourceFile))
			continue;
		if (!_classes.empty() && !_classes.count(strategy.className))
			continue;
		if (!_statuses.empty() && !_statuses.count(status(invariant.id)))
			continue;
		if (!containsText(invariant, _text))
			continue;
		result.emplace_back(invariant);
	}
	return result;
}

Job VerificationRun::launchSymbolicJob(std::vector<std::string> const& _ids, uint32_t _timeoutSeconds, uint32_t _priority)
{
	ensureKnownIds(_ids);
	Job job = makeJob("symbolic", _ids);
	job.state = transitionJobState(job.state, JobEvent::Start);
	for (auto const& id: _ids)
		recordSymbolicAttempt(id, strategyById(m_strategies, id), job, _timeoutSeconds, _priority);
	job.state = transitionJobState(job.state, JobEvent::Complete);
	job.logExcerpt = "Recorded symbolic-first attempts for " + std::to_string(_ids.size()) + " invariant(s).";
	writeJson(m_runDirectory / "jobs" / (job.jobId + ".json"), toJson(job));
	writeJson(m_runDirectory / "reports" / "progress.json", progressReportJson());
	writeText(m_runDirectory / "reports" / "progress.md", progressReportMarkdown());
	return job;
}

Job VerificationRun::launchFuzzJob(std::vector<std::string> const& _ids, uint32_t _seconds, uint32_t _maxInputs, uint32_t _priority, std::string const& _corpus)
{
	ensureKnownIds(_ids);
	Job job = makeJob("fuzz", _ids);
	job.state = transitionJobState(job.state, JobEvent::Start);
	for (auto const& id: _ids)
	{
		auto const& strategy = strategyById(m_strategies, id);
		if (!m_symbolicAttempts.count(id))
			recordSymbolicAttempt(id, strategy, job, strategy.symbolicTimeoutSeconds, _priority);
		recordFuzzAttempt(id, strategy, job, _seconds, _maxInputs, _priority, _corpus);
	}
	job.state = transitionJobState(job.state, JobEvent::Complete);
	job.logExcerpt = "Recorded fuzz fallback scheduling for " + std::to_string(_ids.size()) + " invariant(s).";
	writeJson(m_runDirectory / "jobs" / (job.jobId + ".json"), toJson(job));
	writeJson(m_runDirectory / "reports" / "progress.json", progressReportJson());
	writeText(m_runDirectory / "reports" / "progress.md", progressReportMarkdown());
	return job;
}

Json VerificationRun::progressReportJson() const
{
	Json result = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	Json byStatus = Json::object();
	Json bySource = Json::object();
	Json byClass = Json::object();
	Json byStrategy = Json::object();

	for (auto const& invariant: m_registry)
	{
		auto const& strategy = strategyById(m_strategies, invariant.id);
		increment(byStatus, toString(status(invariant.id)));
		increment(bySource, invariant.sourceFile);
		increment(byClass, strategy.className);
		increment(byStrategy, strategy.symbolicBuilder);
	}

	result["total_invariants"] = m_registry.size();
	result["counts_by_status"] = byStatus;
	result["counts_by_source_file"] = bySource;
	result["counts_by_class"] = byClass;
	result["counts_by_symbolic_strategy"] = byStrategy;
	result["artifact_directory"] = m_runDirectory.generic_string();
	return result;
}

std::string VerificationRun::progressReportMarkdown() const
{
	Json report = progressReportJson();
	std::ostringstream out;
	out << "# Verification Progress\n\n";
	out << "- Run ID: `" << m_runId << "`\n";
	out << "- Registry hash: `" << m_registryHash << "`\n";
	out << "- Solidity version: `" << m_solidityVersion << "`\n";
	out << "- Total invariants: " << m_registry.size() << "\n\n";
	out << "## Counts by status\n\n";
	for (auto const& item: report["counts_by_status"].items())
		out << "- `" << item.key() << "`: " << item.value() << "\n";
	out << "\n## Counts by symbolic strategy\n\n";
	for (auto const& item: report["counts_by_symbolic_strategy"].items())
		out << "- `" << item.key() << "`: " << item.value() << "\n";
	return out.str();
}

Json VerificationRun::artifactListing(std::string const& _kind) const
{
	Json result = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	Json files = Json::array();
	std::map<std::string, std::vector<std::string>> directories{
		{"logs", {"logs"}},
		{"queries", {"queries"}},
		{"counterexamples", {"counterexamples", "minimized-inputs"}},
		{"coverage", {"coverage"}},
		{"reports", {"reports"}},
		{"all", {"logs", "queries", "counterexamples", "coverage", "reports", "minimized-inputs", "jobs"}}
	};
	if (!directories.count(_kind))
		throw std::runtime_error("Unknown artifact kind: " + _kind);

	for (auto const& directory: directories[_kind])
	{
		fs::path path = m_runDirectory / directory;
		if (!fs::is_directory(path))
			continue;
		for (auto const& entry: boost::iterator_range<fs::directory_iterator>(fs::directory_iterator(path), fs::directory_iterator()))
			if (fs::is_regular_file(entry.path()))
			{
				Json file;
				file["path"] = entry.path().generic_string();
				file["size_bytes"] = fs::file_size(entry.path());
				files.push_back(std::move(file));
			}
	}
	result["artifacts"] = files;
	return result;
}

InvariantTestReport VerificationRun::runInvariantTests(InvariantTestOptions const& _options)
{
	InvariantTestRunner runner(*this);
	return runner.run(_options);
}

void VerificationRun::writeRegistrySnapshot() const
{
	Json snapshot = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	snapshot["invariants"] = registryToJson(m_registry);
	Json strategies = Json::array();
	for (auto const& strategy: m_strategies)
		strategies.push_back(toJson(strategy));
	snapshot["strategies"] = std::move(strategies);
	writeJson(m_runDirectory / "registry.snapshot.json", snapshot);
}

void VerificationRun::writeText(fs::path const& _path, std::string const& _contents) const
{
	fs::create_directories(_path.parent_path());
	std::ofstream output(_path.string());
	if (!output)
		throw std::runtime_error("Cannot write artifact: " + _path.string());
	output << _contents;
}

void VerificationRun::writeJson(fs::path const& _path, Json const& _json) const
{
	writeText(_path, util::jsonPrettyPrint(_json) + "\n");
}

Job VerificationRun::makeJob(std::string _type, std::vector<std::string> _ids)
{
	Job job;
	job.runId = m_runId;
	job.jobId = _type + "-" + std::to_string(m_nextJob++);
	job.type = std::move(_type);
	job.ids = std::move(_ids);
	job.artifactDirectory = m_runDirectory;
	return job;
}

void VerificationRun::recordSymbolicAttempt(std::string const& _id, Strategy const& _strategy, Job& _job, uint32_t _timeoutSeconds, uint32_t _priority)
{
	m_statuses[_id] = InvariantStatus::SymbolicQueued;
	uint32_t const timeoutSeconds = _timeoutSeconds == 0 ? _strategy.symbolicTimeoutSeconds : _timeoutSeconds;
	std::string const query = smtQueryFor(_id, _strategy);
	Json solver = runConfiguredSolver(query, timeoutSeconds);
	bool const solverAvailable = solver.value("available", false);

	Json attempt = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	attempt["job_id"] = _job.jobId;
	attempt["id"] = _id;
	attempt["status"] = toString(InvariantStatus::SymbolicInconclusive);
	attempt["symbolic_builder"] = _strategy.symbolicBuilder;
	attempt["symbolic_strategy"] = _strategy.symbolicStrategy;
	attempt["timeout_seconds"] = timeoutSeconds;
	attempt["priority"] = _priority == 0 ? _strategy.defaultPriority : _priority;
	attempt["solver"] = solver;
	attempt["solver_result"] = solver.value("result", "unavailable");
	attempt["proof_certificate"] = "none";
	attempt["reason"] = solverAvailable ?
		"Generic symbolic skeleton was emitted and the configured in-repo solver path returned a result, but no invariant-specific proof obligation is implemented for this builder yet." :
		solver.value("reason", "solver_unavailable");
	writeJson(m_runDirectory / "logs" / (_id + ".symbolic.json"), attempt);

	writeText(m_runDirectory / "queries" / (_id + ".smt2"), query);

	m_symbolicAttempts.insert(_id);
	_job.createdSymbolicAttempts.emplace_back(_id);
	m_statuses[_id] = InvariantStatus::SymbolicInconclusive;
}

void VerificationRun::recordFuzzAttempt(std::string const& _id, Strategy const& _strategy, Job& _job, uint32_t _seconds, uint32_t _maxInputs, uint32_t _priority, std::string const& _corpus)
{
	m_statuses[_id] = InvariantStatus::FuzzQueued;
	Json attempt = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	attempt["job_id"] = _job.jobId;
	attempt["id"] = _id;
	attempt["status"] = toString(InvariantStatus::BlockedByTooling);
	attempt["fuzzer"] = _strategy.fuzzFallback;
	attempt["class"] = _strategy.className;
	attempt["seconds"] = _seconds;
	attempt["max_inputs"] = _maxInputs;
	attempt["priority"] = _priority == 0 ? _strategy.defaultPriority : _priority;
	attempt["corpus"] = _corpus;
	attempt["reason"] = "Fuzz fallback was scheduled after a symbolic attempt record; executable generated oracle runs are available through invariant-verifier test.";
	writeJson(m_runDirectory / "logs" / (_id + ".fuzz.json"), attempt);

	Json coverage = statusEnvelope(m_runId, m_registryHash, m_solidityVersion);
	coverage["id"] = _id;
	coverage["fuzzer"] = _strategy.fuzzFallback;
	coverage["edge_coverage"] = 0;
	coverage["phase_coverage"] = Json::object();
	coverage["oracle_coverage"] = Json::object();
	writeJson(m_runDirectory / "coverage" / (_id + ".json"), coverage);

	writeText(
		m_runDirectory / "minimized-inputs" / (_id + ".txt"),
		"No minimized input: this scheduling command did not execute a fuzzer. Use invariant-verifier test for executable generated oracle runs.\n"
	);
	m_statuses[_id] = InvariantStatus::BlockedByTooling;
}

void VerificationRun::ensureKnownIds(std::vector<std::string> const& _ids) const
{
	if (_ids.empty())
		throw std::runtime_error("At least one invariant ID is required.");
	for (auto const& id: _ids)
		(void)invariantById(id);
}

InvariantTestRunner::InvariantTestRunner(VerificationRun& _run):
	m_run(_run),
	m_registry(_run.registry(), _run.strategies())
{}

std::vector<InvariantTestRegistration> InvariantTestRunner::schedule(InvariantTestOptions const& _options) const
{
	return m_registry.select(_options.ids, _options.classes, _options.includeKnownTruePositives);
}

void InvariantTestRunner::requireRuntimeVM(std::vector<InvariantTestRegistration> const& _selected, InvariantTestOptions const& _options) const
{
	auto it = std::find_if(_selected.begin(), _selected.end(), [](InvariantTestRegistration const& _registration) {
		return _registration.requiresRuntimeVM;
	});
	if (it == _selected.end())
		return;

	std::string const vmPath = runtimeVMPath(_options);
	if (vmPath.empty())
		throw std::runtime_error("Runtime invariant tests require --vm or ETH_EVMONE; selected " + it->id + " needs a VM.");
	if (!isUsableVMPath(vmPath))
		throw std::runtime_error("Runtime invariant tests require --vm or ETH_EVMONE to point to an existing executable or loadable EVMC VM: " + vmPath);
}

bool InvariantTestRunner::shouldStop(InvariantTestOptions const& _options) const
{
	return _options.stopRequested && _options.stopRequested();
}

GeneratedCase InvariantTestRunner::generateCase(
	InvariantTestRegistration const& _registration,
	TestSettings const& _settings,
	uint64_t _iteration,
	uint64_t _userSeed
) const
{
	uint64_t const seed = generatedSeed(m_run.registryHashValue(), _registration.id, _settings, _iteration, _userSeed);
	int const ordinal = invariantOrdinal(_registration.id);

	GeneratedCase generated;
	generated.invariantId = _registration.id;
	generated.caseId = caseId(m_run.registryHashValue(), _registration.id, _settings, _iteration, _userSeed);
	generated.generatorFamily = _registration.generatorFamily;
	generated.oracleFamily = _registration.oracleFamily;
	generated.settings = _settings;
	generated.seed = seed;
	generated.iteration = _iteration;
	generated.requiresRuntimeVM = _registration.requiresRuntimeVM;

	Json input;
	input["ordinal"] = ordinal;
	input["seed"] = seed;
	input["settings_fingerprint"] = picosha2::hash256_hex_string(util::jsonCompactPrint(toJson(_settings))).substr(0, 16);
	input["declarations"] = {"contract C", "function f()", _registration.id};
	input["static_words"] = static_cast<uint64_t>((seed % 4) + 1);
	input["dynamic_bytes"] = static_cast<uint64_t>((seed >> 8) % 129);
	input["metadata_items"] = static_cast<uint64_t>((seed % 5) + 1);
	input["path_parts"] = Json::array({"src", "Case.sol"});
	input["source_unit"] = "src/Case.sol";
	input["remappings"] = Json::array({"@lib/=lib/", "@src/=src/"});
	input["base_slot"] = static_cast<uint64_t>(seed % 17);
	input["byte_width"] = static_cast<uint64_t>(((seed >> 16) % 32) + 1);
	input["bit_width"] = static_cast<uint64_t>(8 * (((seed >> 24) % 4) + 1));
	input["left"] = static_cast<uint64_t>((seed >> 32) & 0xffff);
	input["right"] = static_cast<uint64_t>((seed >> 48) & 0xff);
	input["call_depth"] = static_cast<uint64_t>((seed % 8) + 1);
	input["blocks"] = Json::array({"root", "body"});
	input["identifiers"] = Json::array({"x", "y", _registration.id});
	if (_registration.id == "INV-GLOBAL-009")
		input["bytecode_dependency_cases"] = Json::array({
			"allowed_derived_base_creation",
			"allowed_derived_base_runtime",
			"rejected_direct_self_creation",
			"rejected_reachable_inherited_cycle"
		});
	generated.input = input;

	if (_registration.oracleFamily == "abi_formula_oracle")
		generated.expectedModel = abiExpected(_registration.id, generated.input);
	else if (_registration.oracleFamily == "metadata_cbor_oracle")
		generated.expectedModel = metadataExpected(_registration.id, _settings, generated.input);
	else if (_registration.oracleFamily == "source_resolution_oracle")
		generated.expectedModel = sourceExpected(_registration.id, generated.input);
	else if (_registration.oracleFamily == "layout_formula_oracle")
		generated.expectedModel = layoutExpected(_registration.id, generated.input);
	else if (_registration.oracleFamily == "contract_type_code_oracle")
		generated.expectedModel = contractTypeCodeExpected(_registration.id, generated.input);
	else if (_registration.oracleFamily == "type_value_oracle")
		generated.expectedModel = typeValueExpected(_registration.id, generated.input);
	else if (_registration.oracleFamily == "runtime_trace_oracle")
	{
		InvariantTestOptions options;
		options.vmPath = "configured";
		generated.expectedModel = runtimeExpected(_registration.id, generated.input, options);
	}
	else if (_registration.oracleFamily == "yul_static_oracle")
		generated.expectedModel = yulExpected(_registration.id, generated.input);
	else
		generated.expectedModel = frontendExpected(_registration.id, generated.input);

	return generated;
}

OracleResult InvariantTestRunner::evaluate(GeneratedCase const& _case, InvariantTestRegistration const& _registration, InvariantTestOptions const& _options) const
{
	OracleResult result;
	result.oracleFamily = _registration.oracleFamily;
	result.expected = _case.expectedModel;

	ObservedResult observedResult;
	if (_registration.oracleFamily == "contract_type_code_oracle")
		observedResult = observeContractTypeCode(_case, _registration);
	else if (_registration.oracleFamily == "type_value_oracle")
		observedResult = observeTypeValue(_case, _registration);
	else if (_registration.oracleFamily == "runtime_trace_oracle")
		observedResult = observeRuntime(_case, _registration, _options);
	else if (_registration.oracleFamily == "yul_static_oracle")
		observedResult = observeYul(_case, _registration);
	else
		observedResult = observeCompilerBacked(_case, _registration);

	if (observedResult.outcome == ObligationOutcome::Proved && !observedResult.backendObserved)
		throw std::runtime_error("Invariant checker attempted to prove " + _registration.id + " without a backend observation.");

	result.outcome = observedResult.outcome;
	result.backendObserved = observedResult.backendObserved;
	result.reason = observedResult.reason;
	result.actual = observedResult.actual;
	result.evidence = observedResult.evidence;
	result.passed = result.outcome == ObligationOutcome::Proved;
	result.summary =
		result.outcome == ObligationOutcome::Proved ? "obligation proved by backend observation" :
		result.outcome == ObligationOutcome::Counterexample ? "backend observation produced a counterexample" :
		result.outcome == ObligationOutcome::BlockedByTooling ? "obligation blocked by tooling" :
		"obligation inconclusive";
	return result;
}

void InvariantTestRunner::recordCase(
	InvariantTestReport& _report,
	InvariantTestRegistration const& _registration,
	GeneratedCase const& _case,
	OracleResult const& _result
) const
{
	++_report.totalCases;
	increment(_report.casesByInvariant, _registration.id);
	increment(_report.casesByClass, _registration.strategyClass);
	if (_result.passed)
		++_report.passedCases;
	else
	{
		++_report.failedCases;
		if (_result.outcome == ObligationOutcome::Inconclusive)
			++_report.inconclusiveCases;
		else if (_result.outcome == ObligationOutcome::BlockedByTooling)
			++_report.blockedCases;
	}

	Json record = statusEnvelope(m_run.runId(), m_run.registryHashValue(), m_run.solidityVersion());
	record["registration"] = toJson(_registration);
	record["case"] = toJson(_case);
	record["oracle_result"] = toJson(_result);
	std::ostringstream line;
	line << util::jsonCompactPrint(record) << "\n";
	fs::path logPath = m_run.artifactDirectory() / "logs" / (_registration.id + ".test.jsonl");
	fs::create_directories(logPath.parent_path());
	std::ofstream output(logPath.string(), std::ios::app);
	if (!output)
		throw std::runtime_error("Cannot write invariant test log: " + logPath.string());
	output << line.str();
}

Counterexample InvariantTestRunner::writeCounterexample(
	InvariantTestRegistration const& _registration,
	GeneratedCase const& _case,
	OracleResult const& _result
) const
{
	fs::path directory = m_run.artifactDirectory() / "counterexamples" / _registration.id / _case.caseId;
	fs::create_directories(directory);

	Counterexample counterexample;
	counterexample.generatedCase = _case;
	counterexample.oracleResult = _result;
	counterexample.artifactDirectory = directory;
	counterexample.reproduceCommand =
		"invariant-verifier test --ids " + _registration.id +
		" --iterations 1 --seed " + std::to_string(_case.seed) +
		(_registration.requiresRuntimeVM ? " --vm <path-to-evmone>" : "");

	m_run.writeJson(directory / "case.json", toJson(_case));
	m_run.writeJson(directory / "settings.json", toJson(_case.settings));
	m_run.writeJson(directory / "expected-model.json", _result.expected);
	m_run.writeJson(directory / "actual-result.json", _result.actual);
	m_run.writeText(directory / "reproduce.txt", counterexample.reproduceCommand + "\n");
	return counterexample;
}

void InvariantTestRunner::writeReports(InvariantTestReport const& _report) const
{
	m_run.writeJson(m_run.artifactDirectory() / "reports" / "progress.json", toJson(_report));

	std::ostringstream out;
	out << "# Invariant Test Progress\n\n";
	out << "- Run ID: `" << _report.runId << "`\n";
	out << "- Registry hash: `" << _report.registryHash << "`\n";
	out << "- Solidity version: `" << _report.solidityVersion << "`\n";
	out << "- Selected invariants: " << _report.selectedIds.size() << "\n";
	out << "- Total cases: " << _report.totalCases << "\n";
	out << "- Passed cases: " << _report.passedCases << "\n";
	out << "- Failed cases: " << _report.failedCases << "\n";
	out << "- Inconclusive cases: " << _report.inconclusiveCases << "\n";
	out << "- Blocked cases: " << _report.blockedCases << "\n";
	out << "- Interrupted: " << (_report.interrupted ? "yes" : "no") << "\n\n";
	out << "## Cases by class\n\n";
	for (auto const& item: _report.casesByClass.items())
		out << "- `" << item.key() << "`: " << item.value() << "\n";
	m_run.writeText(m_run.artifactDirectory() / "reports" / "progress.md", out.str());
}

InvariantTestReport InvariantTestRunner::run(InvariantTestOptions const& _options)
{
	auto selected = schedule(_options);
	requireRuntimeVM(selected, _options);

	InvariantTestReport report;
	report.runId = m_run.runId();
	report.registryHash = m_run.registryHashValue();
	report.solidityVersion = m_run.solidityVersion();
	report.artifactDirectory = m_run.artifactDirectory();
	for (auto const& registration: selected)
		report.selectedIds.emplace_back(registration.id);

	auto const start = std::chrono::steady_clock::now();
	auto const deadline = _options.seconds ?
		start + std::chrono::seconds(*_options.seconds) :
		std::chrono::steady_clock::time_point::max();
	bool const unbounded = _options.continuous && !_options.smoke && !_options.iterations && !_options.seconds;
	bool const timeBounded = _options.seconds.has_value();
	uint64_t cycle = 0;

	do
	{
		for (auto const& registration: selected)
		{
			uint64_t const failuresBefore = report.failedCases;
			uint64_t const blockedBefore = report.blockedCases;
			uint64_t const inconclusiveBefore = report.inconclusiveCases;
			ObligationOutcome strongestOutcome = ObligationOutcome::Proved;
			auto const settingsMatrix = m_registry.settingsMatrix(registration);
			uint64_t const iterationsPerSettings = _options.smoke ? 1 : _options.iterations.value_or(1);
			for (auto const& settings: settingsMatrix)
				for (uint64_t iteration = 0; iteration < iterationsPerSettings; ++iteration)
				{
					if (shouldStop(_options) || std::chrono::steady_clock::now() >= deadline)
					{
						report.interrupted = shouldStop(_options);
						writeReports(report);
						return report;
					}

					GeneratedCase generated = generateCase(registration, settings, cycle * iterationsPerSettings + iteration, _options.seed);
					OracleResult oracle = evaluate(generated, registration, _options);
					recordCase(report, registration, generated, oracle);
					if (oracle.outcome == ObligationOutcome::Counterexample)
						strongestOutcome = ObligationOutcome::Counterexample;
					else if (oracle.outcome == ObligationOutcome::BlockedByTooling && strongestOutcome != ObligationOutcome::Counterexample)
						strongestOutcome = ObligationOutcome::BlockedByTooling;
					else if (oracle.outcome == ObligationOutcome::Inconclusive && strongestOutcome == ObligationOutcome::Proved)
						strongestOutcome = ObligationOutcome::Inconclusive;

					if (oracle.outcome == ObligationOutcome::Counterexample)
						report.counterexamples.emplace_back(writeCounterexample(registration, generated, oracle));
				}

			if (strongestOutcome == ObligationOutcome::Counterexample)
				m_run.m_statuses[registration.id] = InvariantStatus::FuzzCounterexample;
			else if (report.blockedCases > blockedBefore)
				m_run.m_statuses[registration.id] = InvariantStatus::BlockedByTooling;
			else if (report.inconclusiveCases > inconclusiveBefore)
				m_run.m_statuses[registration.id] = InvariantStatus::SymbolicInconclusive;
			else if (report.failedCases == failuresBefore)
				m_run.m_statuses[registration.id] = InvariantStatus::FuzzNoFindings;
			else
				m_run.m_statuses[registration.id] = InvariantStatus::FuzzCounterexample;
			report.statusesByInvariant[registration.id] = toString(m_run.m_statuses[registration.id]);
		}

		++cycle;
		if (!unbounded && !timeBounded)
			break;
	}
	while (!shouldStop(_options) && std::chrono::steady_clock::now() < deadline);

	report.interrupted = shouldStop(_options);
	writeReports(report);
	return report;
}

} // namespace solidity::tools::verification
