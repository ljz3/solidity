// SPDX-License-Identifier: GPL-3.0
pragma solidity >=0.8.0;

contract A {}

contract C is A {
    function f() public pure returns (bytes memory) {
        return type(A).creationCode;
    }
}
