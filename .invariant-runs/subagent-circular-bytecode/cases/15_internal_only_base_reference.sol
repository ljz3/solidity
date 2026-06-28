contract Base {
    function hidden() internal pure returns (bytes memory) {
        return type(Derived).creationCode;
    }
}

contract Derived is Base {
    function code() public pure returns (bytes memory) {
        return type(Base).creationCode;
    }
}
