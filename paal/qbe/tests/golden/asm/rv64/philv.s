.text
.balign 16
.globl t0
t0:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li a0, 128
	li t0, 256
.L1:
	mv t1, a0
	srlw a0, t0, 1
	beqz a0, .L3
	mv t0, t1
	j .L1
.L3:
	mv a0, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type t0, @function
.size t0, .-t0
/* end function t0 */

.text
.balign 16
.globl t1
t1:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t0, 256
	li a0, 128
.L6:
	mv t1, a0
	srlw a0, t0, 1
	beqz a0, .L8
	mv t0, t1
	j .L6
.L8:
	mv a0, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type t1, @function
.size t1, .-t1
/* end function t1 */

.section .note.GNU-stack,"",@progbits
